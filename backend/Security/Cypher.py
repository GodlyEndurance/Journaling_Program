'''
Cypher.py
Manages encryption and decryption operations within the journaling program.
'''
import os
import sys
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from argon2.low_level import hash_secret_raw, Type

# config lives in the Journaling package, which has no package/path link to
# Security. Add it to sys.path so TEST_MODE can be checked here too.
_JOURNALING_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Journaling")
if _JOURNALING_DIR not in sys.path:
    sys.path.insert(0, _JOURNALING_DIR)

import config

'''
The actual place where encryption and decryption operations take place.

Sections of this file:
Section 1: CYPHER encryption and decryption
Section 2: Generating Cryptographic Keys
'''


class Cypher():
    def __init__(self):
        self.NONCE_SIZE = 12  # 12 bytes for AES-GCM nonce
        self.SALT_SIZE = 16  # 16 bytes for salt
        self.KEY_SIZE = 32  # 32 bytes for AES-256 key

    # ===================== SECTION 1: CYPHER encryption and decryption =====================
    # cypher: AES-256 GCM library
    # Plaintext/key bytes are never printed, even in TEST_MODE, since this is
    # the exact material encryption exists to protect. Only lengths are logged.
    # For encrypting datakey and File, separately
    def encrypt(self, plaintext: bytes, key: bytes, aad: bytes | None = None) -> bytes:
        if (config.TEST_MODE): print(f"\nEncrypting: [{len(plaintext)} bytes of plaintext]")
        nonce = os.urandom(self.NONCE_SIZE)                      # new nonce every call
        encryptedKey_Tag = AESGCM(key).encrypt(nonce, plaintext, aad)   # encrypted data + tag
        result = nonce + encryptedKey_Tag
        print(f"Encryption complete: [{len(result)} bytes of ciphertext]")
        return result

    def decrypt(self, data: bytes, key: bytes, aad: bytes | None = None) -> bytes:
        if (config.TEST_MODE): print(f"\nDecrypting: [{len(data)} bytes of ciphertext]")
        nonce = data[:self.NONCE_SIZE]
        encryptedKey_Tag = data[self.NONCE_SIZE:]
        plaintext = AESGCM(key).decrypt(nonce, encryptedKey_Tag, aad)
        print(f"Decryption complete: [{len(plaintext)} bytes of plaintext]")
        return plaintext

    # ===================== SECTION 2: Generating Cryptographic Keys =====================
    # To be used with User's raw symmetric key for generateWrappingKey (1)
    def generateSalt(self) -> bytes:
        salt = os.urandom(self.SALT_SIZE)
        print(f"\nGenerated salt: [{len(salt)} bytes]")
        return salt

    # Transform private key with a salt using Argon2id to generate a wrapping key (2)
    # The hash is invertible, so that only the holder of the correct private key phrase can derive the wrapping key and decrypt the dataKey.
    def generateWrappingKey(self, salt, privateKeyPhrase) -> bytes:
        if (config.TEST_MODE): print(f"\nGenerating wrapping key from passphrase: [redacted] and salt: [{len(salt)} bytes]")
        wrappingKey = self.hashPrivateKey(salt, privateKeyPhrase)
        print(f"Wrapping key generated: [{len(wrappingKey)} bytes]")
        return wrappingKey

    # To be used with wrappingKey for keyManager.encryptDataKey to encrypt this data key (or AES symmetric key) (3)
    def generateDataKey(self) -> bytes:
        dataKey = os.urandom(self.KEY_SIZE)
        print(f"\nGenerated data key: [{len(dataKey)} bytes]")
        return dataKey

    # Cypher.Section 2 (4) 
    # Envelope encryption: the dataKey is encrypted (wrapped) with a key derived from the user's private key phrase.
    # The reason why you would want to encrypt the dataKey (the encryption/decryption key) is because the attacker Eve
    # can gain access to the encrypted file but cannot decrypt the encrypted dataKey (and read the file),
    # for she would need the plaintext dataKey / AES symmetric key.
    # Returns (for keyRecordDB) salt, wrappedKey
    def encryptDataKey(self, userPrivateKey, dataKey: bytes) -> bytes:
        if (config.TEST_MODE): print(f"\nEncrypting dataKey: [{len(dataKey)} bytes]")
        # Generate WrappingKey
        salt = self.generateSalt()
        wrappingKey = self.generateWrappingKey(salt, userPrivateKey)

        # Generate wrappedKey
        # encryptKey = wrappedKey = Encrypt(wrappingKey, dataKey) + tag + nonce
        encryptKey = self.encrypt(dataKey, wrappingKey)

        print(f"DataKey encrypted (wrapped): [{len(encryptKey)} bytes]")
        return salt, encryptKey

    # PRIVATE
    def hashPrivateKey(self, salt, privateKeyPhrase) -> bytes:
        if (config.TEST_MODE): print(f"\nTransforming private key phrase: [redacted] with salt: [{len(salt)} bytes]")
        key = hash_secret_raw(
            secret=self._asStr(privateKeyPhrase).encode("utf-8"),
            salt=salt,
            time_cost=3,          # iterations
            memory_cost=65536,    # 64 MiB, in KiB
            parallelism=4,
            hash_len=self.KEY_SIZE,
            type=Type.ID,         # Argon2id hash function
        )
        print(f"Private key phrase transformed: [{len(key)} bytes]")
        return key

    # Normalize a passphrase to str, since hashPrivateKey encodes it internally.
    @staticmethod
    def _asStr(phrase) -> str:
        return phrase.decode("utf-8") if isinstance(phrase, bytes) else phrase

