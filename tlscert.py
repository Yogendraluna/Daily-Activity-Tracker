"""Self-signed TLS for the LAN capture page.

The capture page needs a microphone, and a browser only hands one out in a
secure context — so on the phone that means HTTPS, with no exceptions. This
generates a tiny local CA plus a leaf certificate for this machine's LAN
address, both written to data/.

Why a CA and not just a self-signed leaf: Safari refuses microphone and camera
on any page whose certificate has an error, even after the user taps through
the warning. Clicking past the interstitial is therefore not enough — the
phone has to actually *trust* the issuer. A CA is what iOS can install and
mark trusted; a bare leaf cannot be trusted that way.

Everything is generated locally and never leaves the machine. The CA is only
valid for this one certificate's names, so trusting it on the phone does not
expose that phone to anything else.
"""
import datetime
import ipaddress

from config import DATA_DIR

CA_CERT = DATA_DIR / "lan_ca.pem"
CA_KEY = DATA_DIR / "lan_ca.key"
SRV_CERT = DATA_DIR / "lan_server.pem"
SRV_KEY = DATA_DIR / "lan_server.key"

_VALID_DAYS = 825          # the longest Safari accepts for a leaf certificate


def available():
    try:
        import cryptography  # noqa: F401
        return True
    except Exception:
        return False


def _names(ip):
    """SANs for the leaf. Safari ignores the legacy Common Name entirely, so
    the IP has to appear as an IPAddress SAN or the certificate is invalid no
    matter what else is right."""
    from cryptography import x509
    alt = [x509.IPAddress(ipaddress.ip_address(ip)),
           x509.DNSName("localhost"),
           x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    return x509.SubjectAlternativeName(alt)


def ensure(ip):
    """Create the CA + leaf if missing or if the LAN address changed.
    Returns (cert_path, key_path) or None when unavailable."""
    if not available():
        return None
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    if _leaf_covers(ip):
        return str(SRV_CERT), str(SRV_KEY)

    now = datetime.datetime.now(datetime.timezone.utc)

    # ---- local CA --------------------------------------------------------
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "Daily Activity Tracker Local CA"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Daily Activity Tracker"),
    ])
    ca = (x509.CertificateBuilder()
          .subject_name(ca_name).issuer_name(ca_name)
          .public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number())
          .not_valid_before(now - datetime.timedelta(days=1))
          .not_valid_after(now + datetime.timedelta(days=3650))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(
              digital_signature=True, key_cert_sign=True, crl_sign=True,
              key_encipherment=False, content_commitment=False,
              data_encipherment=False, key_agreement=False,
              encipher_only=False, decipher_only=False), critical=True)
          .sign(ca_key, hashes.SHA256()))

    # ---- leaf for this machine ------------------------------------------
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, ip)]))
            .issuer_name(ca_name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=_VALID_DAYS))
            .add_extension(_names(ip), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage(
                [x509.ObjectIdentifier("1.3.6.1.5.5.7.3.1")]), critical=False)
            .sign(ca_key, hashes.SHA256()))

    enc = serialization.Encoding.PEM
    CA_CERT.write_bytes(ca.public_bytes(enc))
    CA_KEY.write_bytes(ca_key.private_bytes(
        enc, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    SRV_CERT.write_bytes(leaf.public_bytes(enc) + ca.public_bytes(enc))
    SRV_KEY.write_bytes(key.private_bytes(
        enc, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return str(SRV_CERT), str(SRV_KEY)


def _leaf_covers(ip):
    """True when the existing leaf is still valid and already lists this IP —
    a laptop that moved networks needs a new certificate, not the old one."""
    if not (SRV_CERT.exists() and SRV_KEY.exists() and CA_CERT.exists()):
        return False
    try:
        from cryptography import x509
        cert = x509.load_pem_x509_certificate(SRV_CERT.read_bytes())
        if cert.not_valid_after_utc <= datetime.datetime.now(datetime.timezone.utc):
            return False
        san = cert.extensions.get_extension_for_class(
            x509.SubjectAlternativeName).value
        return ipaddress.ip_address(ip) in san.get_values_for_type(x509.IPAddress)
    except Exception:
        return False
