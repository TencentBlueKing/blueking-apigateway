# -*- coding: utf-8 -*-
#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
# Copyright (C) Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
#     http://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.
#
import base64
import hashlib
import hmac
from typing import Tuple, Union

from bkcrypto import constants as bkcrypto_constants
from bkcrypto.asymmetric import options as bkcrypto_options
from bkcrypto.contrib.basic.ciphers import get_asymmetric_cipher
from blue_krill.encrypt.handler import EncryptHandler
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.utils.encoding import force_bytes

from .cipher import AESGCMCipher


def secrets_match(value: object, expected: object) -> bool:
    if not isinstance(value, str) or not isinstance(expected, str) or not value or not expected:
        return False

    # compare_digest 只支持 ASCII 字符串，转为 UTF-8 字节以兼容非 ASCII 凭证。
    try:
        return hmac.compare_digest(value.encode("utf-8"), expected.encode("utf-8"))
    except UnicodeEncodeError:
        return False


class RSAKeyValidationError(Exception):
    """RSA 密钥校验失败"""


def get_public_key_from_private_key(pem_private_key: Union[str, bytes]) -> bytes:
    try:
        private_key = serialization.load_pem_private_key(force_bytes(pem_private_key), password=None)
    except Exception as err:  # pylint: disable=broad-except
        raise RSAKeyValidationError(str(err))

    return private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM, format=serialization.PublicFormat.SubjectPublicKeyInfo
    )


class KeyGenerator:
    def generate_rsa_key(self, length=2048) -> Tuple[bytes, bytes]:
        """
        生成一个新的密钥
        """
        # public_exponent: The public exponent of the new key. Either 65537 or 3 (for legacy purposes).
        # Almost everyone should use 65537.
        # more: https://cryptography.io/en/latest/hazmat/primitives/asymmetric/rsa/#generation
        key = rsa.generate_private_key(public_exponent=65537, key_size=length)

        private_key = key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )

        public_key = key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM, format=serialization.PublicFormat.SubjectPublicKeyInfo
        )

        return (private_key.strip(), public_key.strip())


class KeyValidator:
    def validate_rsa_key(self, private_key: bytes, public_key: bytes):
        """
        校验 RSA 密钥

        - https://cryptography.io/en/latest/hazmat/primitives/asymmetric/rsa/#key-loading
        """
        expected_public_key = get_public_key_from_private_key(private_key)
        if expected_public_key.strip() != public_key:
            raise RSAKeyValidationError("public key not match")


def calculate_fingerprint(content):
    """
    For specification, see RFC4716, section 4
    """
    key = base64.b64decode("".join(content.splitlines()[1:-1]).encode("ascii"))
    fp_plain = hashlib.md5(key).hexdigest()
    return ":".join(a + b for a, b in zip(fp_plain[::2], fp_plain[1::2]))


class BkCrypto:
    def __init__(self):
        self._encrypt_handler = EncryptHandler(
            encrypt_cipher_type=settings.ENCRYPT_CIPHER_TYPE,
            secret_key=settings.BKKRILL_ENCRYPT_SECRET_KEY,
        )

    def encrypt(self, plaintext) -> str:
        return self._encrypt_handler.encrypt(plaintext)

    def decrypt(self, encrypted_text) -> str:
        return self._encrypt_handler.decrypt(encrypted_text)


class CustomCrypto:
    def __init__(self):
        self._jwt_cipher = AESGCMCipher(
            force_bytes(settings.JWT_CRYPTO_KEY),
            force_bytes(settings.CRYPTO_NONCE),
        )

    def encrypt(self, plaintext) -> str:
        return self._jwt_cipher.encrypt_to_hex(plaintext)

    def decrypt(self, encrypted_text) -> str:
        return self._jwt_cipher.decrypt_from_hex(encrypted_text)


def get_crypto():
    if settings.BK_CRYPTO_TYPE == settings.CRYPTO_TYPE_APIGW_CUSTOM:
        return CustomCrypto()
    if settings.BK_CRYPTO_TYPE in ("SHANGMI", "CLASSIC"):
        return BkCrypto()

    raise ValueError(f"Unknown encrypt cipher type: {settings.BK_CRYPTO_TYPE}")


def decrypt_frontend_encrypted_value(encrypted_value: str) -> str:
    """
    :param encrypted_value: Base64 编码的 RSA 密文，填充方式为 OAEP，哈希算法（含 MGF1）为 SHA-256
    """
    cipher_type = bkcrypto_constants.AsymmetricCipherType.RSA.value
    cipher = get_asymmetric_cipher(
        cipher_type=cipher_type,
        cipher_options={
            cipher_type: bkcrypto_options.RSAAsymmetricOptions(
                public_key_string=settings.FRONTEND_ENCRYPT_PUBLIC_KEY,
                private_key_string=settings.FRONTEND_ENCRYPT_PRIVATE_KEY,
                padding=bkcrypto_constants.RSACipherPadding.PKCS1_OAEP,
                oaep_hash=hashes.SHA256(),
                mgf1_hash=hashes.SHA256(),
                # 密文只能是单个 RSA 块，超长明文由前端直接报错
                enable_segmented_encryption=False,
            ),
        },
    )
    return cipher.decrypt(encrypted_value)
