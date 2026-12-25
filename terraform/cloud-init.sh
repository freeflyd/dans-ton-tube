#!/bin/bash
set -e

# ==========================================================
# Packages
# ==========================================================
export DEBIAN_FRONTEND=noninteractive
apt update && apt install -y apache2 apache2-utils openssl php libapache2-mod-php \
    php-curl php-xml composer

# ==========================================================
# Modules Apache
# ==========================================================
a2enmod ssl rewrite auth_basic authn_file headers

# ==========================================================
# Certificat auto-signé
# ==========================================================
mkdir -p /etc/apache2/ssl
PUBLIC_IP=$(curl -s http://100.100.100.200/latest/meta-data/eipv4 2>/dev/null || hostname -I | awk '{print $1}')

openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
    -keyout /etc/apache2/ssl/danstontube.key \
    -out /etc/apache2/ssl/danstontube.crt \
    -subj "/C=FR/ST=Bretagne/L=Rennes/O=DansTonTube/CN=$PUBLIC_IP"

# ==========================================================
# Auth Basic
# ==========================================================
htpasswd -cb /etc/apache2/.htpasswd ${apache_admin_user} ${apache_admin_password}

# ==========================================================
# SDK OSS PHP
# ==========================================================
mkdir -p /var/www/danstontube
cd /var/www/danstontube
HOME=/root COMPOSER_ALLOW_SUPERUSER=1 composer require aliyuncs/oss-sdk-php --no-interaction

# ==========================================================
# Proxy PHP
# ==========================================================
cat > /var/www/danstontube/oss-proxy.php << 'PHPEOF'
<?php
require_once '/var/www/danstontube/vendor/autoload.php';

use OSS\OssClient;
use OSS\Core\OssException;

$ENDPOINT   = $_SERVER['OSS_ENDPOINT'] ?? getenv('OSS_ENDPOINT') ?? 'https://oss-eu-west-2.aliyuncs.com';
$BUCKET     = $_SERVER['OSS_BUCKET'] ?? getenv('OSS_BUCKET') ?? 'dans-ton-tube';

$path = $_GET['path'] ?? '';

try {
    $accessKeyId = '';
    $accessKeySecret = '';
    $securityToken = null;

    // 1. Essai de récupération via le Rôle RAM (ECS Metadata Service)
    $roleName = "dtt-ecs-oss-role";
    $metadataUrl = "http://100.100.100.200/latest/meta-data/ram/security-credentials/" . $roleName;

    $ch = curl_init();
    curl_setopt($ch, CURLOPT_URL, $metadataUrl);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 2); // Court timeout pour ne pas ralentir le fallback
    $response = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    if ($httpCode === 200 && !empty($response)) {
        $creds = json_decode($response, true);
        if (json_last_error() === JSON_ERROR_NONE && isset($creds['AccessKeyId'], $creds['AccessKeySecret'], $creds['SecurityToken'])) {
            $accessKeyId = $creds['AccessKeyId'];
            $accessKeySecret = $creds['AccessKeySecret'];
            $securityToken = $creds['SecurityToken'];
        }
    }

    // 2. Repli vers les variables d'environnement Apache
    if (empty($accessKeyId)) {
        $accessKeyId = $_SERVER['OSS_ACCESS_KEY_ID'] ?? getenv('OSS_ACCESS_KEY_ID') ?? '';
        $accessKeySecret = $_SERVER['OSS_ACCESS_KEY_SECRET'] ?? getenv('OSS_ACCESS_KEY_SECRET') ?? '';
    }

    // Extraction de la région
    $region = '';
    if (preg_match('/oss-([^.]+)\.aliyuncs\.com/', $ENDPOINT, $matches)) {
        $region = $matches[1];
    }

    // Configuration de l'OssClient avec la signature V4
    $config = array(
        'accessKeyId' => $accessKeyId,
        'accessKeySecret' => $accessKeySecret,
        'securityToken' => $securityToken,
        'endpoint' => $ENDPOINT,
        'signatureVersion' => OssClient::OSS_SIGNATURE_VERSION_V4,
        'region' => $region
    );
    $ossClient = new OssClient($config);

    // ListObjects si pas de path mais prefix présent
    if (empty($path) && isset($_GET['prefix'])) {
        $options = [
            OssClient::OSS_PREFIX   => $_GET['prefix'] ?? '',
            OssClient::OSS_MAX_KEYS => intval($_GET['max-keys'] ?? 100),
        ];
        $result = $ossClient->listObjects($BUCKET, $options);
        $keys = [];
        foreach ($result->getObjectList() as $obj) {
            $keys[] = $obj->getKey();
        }
        header('Content-Type: application/json');
        header('Access-Control-Allow-Origin: *');
        echo json_encode(['keys' => $keys]);
        exit;
    }

    // Pour les vidéos : redirection via URL signée (évite de charger en mémoire)
    if (str_starts_with($path, 'videos/')) {
        $signedUrl = $ossClient->signUrl($BUCKET, ltrim($path, '/'), 3600, 'GET');
        header('Location: ' . $signedUrl);
        exit;
    }

    // GetObject avec support Range
    $options = [];
    if (isset($_SERVER['HTTP_RANGE'])) {
        $options[OssClient::OSS_RANGE] = $_SERVER['HTTP_RANGE'];
        http_response_code(206);
    }

    $content = $ossClient->getObject($BUCKET, ltrim($path, '/'), $options);

    // Headers
    $meta = $ossClient->getObjectMeta($BUCKET, ltrim($path, '/'));
    header('Content-Type: ' . ($meta['content-type'] ?? 'application/octet-stream'));
    header('Accept-Ranges: bytes');
    if (isset($meta['content-length'])) {
        header('Content-Length: ' . $meta['content-length']);
    }
    header('Access-Control-Allow-Origin: *');

    echo $content;

} catch (OssException $e) {
    http_response_code(500);
    echo $e->getMessage();
}
PHPEOF

# ==========================================================
# VirtualHost HTTP → HTTPS
# ==========================================================
cat > /etc/apache2/sites-available/danstontube-http.conf << APACHEEOF
<VirtualHost *:80>
    ServerName $PUBLIC_IP
    Redirect permanent / https://$PUBLIC_IP/
</VirtualHost>
APACHEEOF

# ==========================================================
# Variables d'Environnement Apache (Sécurité)
# ==========================================================
cat > /etc/apache2/oss-secrets.conf << APACHEEOF
SetEnv OSS_ACCESS_KEY_ID "${oss_access_key_id}"
SetEnv OSS_ACCESS_KEY_SECRET "${oss_access_key_secret}"
SetEnv OSS_ENDPOINT "${oss_endpoint}"
SetEnv OSS_BUCKET "${bucket_name}"
APACHEEOF
chmod 600 /etc/apache2/oss-secrets.conf

# ==========================================================
# VirtualHost HTTPS
# ==========================================================
cat > /etc/apache2/sites-available/danstontube-https.conf << APACHEEOF
<VirtualHost *:443>
    ServerName $PUBLIC_IP
    DocumentRoot /var/www/danstontube

    Include /etc/apache2/oss-secrets.conf
    
    SSLEngine on
    SSLCertificateFile /etc/apache2/ssl/danstontube.crt
    SSLCertificateKeyFile /etc/apache2/ssl/danstontube.key

    Header always set X-Content-Type-Options "nosniff"
    Header always set X-Frame-Options "DENY"
    Header always set Strict-Transport-Security "max-age=31536000"

    <Directory /var/www/danstontube>
        Options -Indexes
        AllowOverride None
        AuthType Basic
        AuthName "DansTonTube - Acces restreint"
        AuthUserFile /etc/apache2/.htpasswd
        Require valid-user
    </Directory>

    ErrorLog /var/log/apache2/danstontube-error.log
    CustomLog /var/log/apache2/danstontube-access.log combined
</VirtualHost>
APACHEEOF

a2dissite 000-default
a2ensite danstontube-http
a2ensite danstontube-https

# ==========================================================
# index.html — Décodage et injection de l'IP publique
# ==========================================================
echo '${index_html_b64}' | base64 -d > /tmp/index.html
sed -i "s|PLACEHOLDER_IP|$PUBLIC_IP|g" /tmp/index.html
mv /tmp/index.html /var/www/danstontube/index.html

systemctl restart apache2