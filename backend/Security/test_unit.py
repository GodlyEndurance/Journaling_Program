'''
test_unit.py

The test_* is the syntax for pytest.
Covers the Security section: KeyRecord, EncryptedFile, Cypher, KeyManager, User.

'''
import os
import copy
from datetime import datetime, timedelta

import pytest
from cryptography.exceptions import InvalidTag

from KeyRecord import KeyRecord, KeyStatus
from EncryptedFile import EncryptedFile
from Cypher import Cypher
from KeyManager import KeyManager, CorruptedEntryError, SecurityVerificationError
from Database import DatabaseAdapter
from EncryptionManager import EncryptionManager
from HelpDesk import HelpDesk
from User import User
from StorageNode import File, StorageNode, EntryType

# TODO:
# - Database Adapters
# - EncryptionManager using fake adapters and testing key rotation to Journal DB and decryption with retired keys

# ---- Helpers ----

def make_user(privateKey="correct horse battery staple", username="alice"):
    user = User(username, "alice@example.com")
    user.setPrivateKey(privateKey)
    return user

def make_file(name="2026-10-30", data="Today's entry.", favorite=False):
    file = File()
    file.setName(name)
    file.setEntryType(EntryType.D)
    file.setEntryNum(1)
    file.setData(data)
    file.setFavorite(favorite)
    file.setDateModified(name)
    return file

class FakeJournalDBAdapter:
    # Minimal in-memory stand-in for JournalEntryDatabaseAdapter, used to test
    # rotateKey and EncryptionManager.Encrypt. Method names follow the
    # DatabaseAdapter contract (add/get/getAll/update/delete/deleteAll).
    def __init__(self):
        self.entries = []

    def add(self, journalEntry):
        self.entries.append(journalEntry)

    def getAll(self, username):
        return self.entries

    def update(self, entry):
        pass  # entries are mutated in place by KeyManager.rotateKey

    def deleteAll(self, username):
        self.entries = []

class FakeKeyRecordDBAdapter:
    # Minimal in-memory stand-in for KeyRecordDatabaseAdapter, keyed by key
    # version, used to test EncryptionManager (where a retired key may need
    # to be looked back up to decrypt an older entry). Stores deep copies
    # (like a real DB round-trip would) so tests can catch a missing
    # update() call instead of silently passing via object identity. Method
    # names follow the DatabaseAdapter contract (add/get/getAll/update/delete/deleteAll).
    def __init__(self):
        self.records = {}

    def add(self, keyRecord):
        self.records[keyRecord.getKeyVersion()] = copy.deepcopy(keyRecord)

    def get(self, username, keyVersion):
        return self.records.get(keyVersion)

    # Mirrors the real adapter's WHERE status = 'Current' query -- at most
    # one record should ever be ACTIVE for a given user.
    def getCurrent(self, username):
        for record in self.records.values():
            if record.getStatus() == KeyStatus.ACTIVE:
                return record
        return None

    def update(self, keyRecord):
        self.records[keyRecord.getKeyVersion()] = copy.deepcopy(keyRecord)

    def deleteAll(self, username):
        self.records = {}


# KeyRecord tests

def test_KeyStatus_values():
    assert KeyStatus.ACTIVE.value == "Current"
    assert KeyStatus.RETIRED.value == "Retired"

def test_KeyRecord_init_defaults_to_active():
    record = KeyRecord(1, b"salt", b"wrapped-key")
    assert record.getKeyVersion() == 1
    assert record.getSalt() == b"salt"
    assert record.getEncryptedKey() == b"wrapped-key"
    assert record.getStatus() == KeyStatus.ACTIVE

def test_KeyRecord_setters():
    record = KeyRecord(1, b"salt", b"wrapped-key")
    record.setKeyVersion(2)
    record.setUsername("alice")
    record.setStatus(KeyStatus.RETIRED)
    assert record.getKeyVersion() == 2
    assert record.getUsername() == "alice"
    assert record.getStatus() == KeyStatus.RETIRED

## Edge Cases

# Database tests


## Edge Cases

def test_DatabaseAdapter_requires_connection_string():
    with pytest.raises(TypeError):
        DatabaseAdapter()

def test_DatabaseAdapter_base_methods_are_abstract():
    adapter = DatabaseAdapter("fake-connection-string")
    with pytest.raises(BaseException):
        adapter.connect()
    with pytest.raises(BaseException):
        adapter.disconnect()


# Cypher tests

def test_Cypher_encrypt_decrypt_roundtrip():
    cypher = Cypher()
    key = os.urandom(32)
    plaintext = b"super secret data"

    cyphertext = cypher.encrypt(plaintext, key)

    assert cyphertext != plaintext
    assert cypher.decrypt(cyphertext, key) == plaintext

def test_Cypher_generateWrappingKey_is_deterministic_for_same_salt_and_phrase():
    cypher = Cypher()
    salt = cypher.generateSalt()

    key1 = cypher.generateWrappingKey(salt, "my passphrase")
    key2 = cypher.generateWrappingKey(salt, "my passphrase")

    assert key1 == key2

def test_Cypher_generateWrappingKey_differs_for_different_passphrase():
    cypher = Cypher()
    salt = cypher.generateSalt()

    key1 = cypher.generateWrappingKey(salt, "passphrase one")
    key2 = cypher.generateWrappingKey(salt, "passphrase two")

    assert key1 != key2

## Edge Cases

def test_Cypher_decrypt_wrong_key_raises_InvalidTag():
    cypher = Cypher()
    key = os.urandom(32)
    wrongKey = os.urandom(32)
    ciphertext = cypher.encrypt(b"secret", key)

    with pytest.raises(InvalidTag):
        cypher.decrypt(ciphertext, wrongKey)

# KeyManager tests

def test_generateKeyRecord_first_key_is_version_1_and_active():
    keyManager = KeyManager()
    user = make_user()

    record = keyManager.generateKeyRecord(user)

    assert record.getKeyVersion() == 1
    assert record.getStatus() == KeyStatus.ACTIVE
    assert keyManager.getKeyRecord() is record

def test_generateKeyRecord_increments_version_and_retires_previous():
    keyManager = KeyManager()
    user = make_user()

    first = keyManager.generateKeyRecord(user)
    second = keyManager.generateKeyRecord(user)

    assert second.getKeyVersion() == first.getKeyVersion() + 1
    assert first.getStatus() == KeyStatus.RETIRED
    assert second.getStatus() == KeyStatus.ACTIVE
    assert keyManager.getKeyRecord() is second

def test_generateSymmetricKey_updates_user():
    keyManager = KeyManager()
    user = make_user(privateKey="old passphrase")

    _, newPassphrase = keyManager.generateSymmetricKey(user, "old passphrase")

    assert user.getPrivateKey() == newPassphrase
    assert newPassphrase != "old passphrase"

def test_generateSymmetricKey_with_no_existing_key_just_sets_passphrase():
    keyManager = KeyManager()
    user = make_user(privateKey="old passphrase")

    keyRecord, newPassphrase = keyManager.generateSymmetricKey(user, "old passphrase")

    assert keyRecord is None  # nothing to re-wrap yet
    assert user.getPrivateKey() == newPassphrase

def test_generateSymmetricKey_rewraps_key_without_rekeying_or_touching_entries():
    # Changing the passphrase should re-wrap the SAME dataKey (new salt +
    # encryptedKey under the new passphrase) rather than generating a new
    # dataKey -- so the key version never changes and no journal entries
    # need to be re-encrypted.
    keyManager = KeyManager()
    user = make_user(privateKey="old passphrase")
    original = keyManager.generateKeyRecord(user)
    originalSalt = original.getSalt()
    originalEncryptedKey = original.getEncryptedKey()

    updated, _ = keyManager.generateSymmetricKey(user, "old passphrase")

    assert updated is original  # same KeyRecord object, same key version
    assert updated.getKeyVersion() == original.getKeyVersion()
    assert updated.getSalt() != originalSalt
    assert updated.getEncryptedKey() != originalEncryptedKey

def test_generateSymmetricKey_wrong_old_passphrase_raises_CorruptedEntryError():
    keyManager = KeyManager()
    user = make_user(privateKey="old passphrase")
    keyManager.generateKeyRecord(user)

    with pytest.raises(CorruptedEntryError):
        keyManager.generateSymmetricKey(user, "wrong passphrase")

    # Nothing should have changed: user's passphrase stays the old one.
    assert user.getPrivateKey() == "old passphrase"

def test_generateSymmetricKey_then_decryptFile_with_new_passphrase_still_works():
    keyManager = KeyManager()
    user = make_user(privateKey="old passphrase")
    keyManager.generateKeyRecord(user)
    file = make_file(data="entry encrypted before passphrase change")

    encrypted = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())

    keyManager.generateSymmetricKey(user, "old passphrase")

    decrypted = keyManager.decryptFile(encrypted, user.getPrivateKey(), keyManager.getKeyRecord())
    assert decrypted.getData() == "entry encrypted before passphrase change"

def test_HelpDesk_verifySecurityAnswers_matches_correct_answers_case_and_whitespace_insensitive():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user()
    helpDesk.setupSecurityQuestions(user, {"What is your pet's name?": "Fluffy"})

    assert helpDesk.verifySecurityAnswers(user, {"What is your pet's name?": "  fluffy  "})


def test_encryptFile_produces_EncryptedFile_with_plaintext_metadata_and_ciphertext():
    keyManager = KeyManager()
    user = make_user()
    keyManager.generateKeyRecord(user)
    file = make_file(data="my private journal entry", favorite=True)

    encrypted = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())

    assert isinstance(encrypted, EncryptedFile)
    assert encrypted.getName() == file.getName()
    assert encrypted.getFavorite() == file.getFavorite()
    assert encrypted.getDateModified() == file.getDateModified()
    assert encrypted.getKeyVersion() == keyManager.getKeyRecord().getKeyVersion()
    assert encrypted.getCyphertext() != b""
    assert b"my private journal entry" not in encrypted.getCyphertext()

def test_encryptFile_then_decryptFile_roundtrip_restores_original_data():
    keyManager = KeyManager()
    user = make_user()
    keyManager.generateKeyRecord(user)
    file = make_file(data="round trip content")

    encrypted = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())
    decrypted = keyManager.decryptFile(encrypted, user.getPrivateKey(), keyManager.getKeyRecord())

    assert decrypted.getData() == file.getData()
    assert decrypted.getName() == file.getName()
    assert decrypted.getEntryType() == file.getEntryType()
    assert decrypted.getEntryNum() == file.getEntryNum()

def test_rotateKey_reencrypts_all_entries_under_new_key():
    keyManager = KeyManager()
    user = make_user()
    keyManager.generateKeyRecord(user)
    file = make_file(data="entry encrypted under key v1")
    encrypted = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())
    assert encrypted.getKeyVersion() == 1

    adapter = FakeJournalDBAdapter()
    adapter.entries.append(encrypted)

    # "Rotating" is just generating a key while one already exists, with a
    # journalDBAdapter given so existing entries get re-encrypted too.
    newRecord = keyManager.generateKeyRecord(user, adapter)
    oldRecord = keyManager.previousKey

    assert newRecord.getKeyVersion() == 2
    assert encrypted.getKeyVersion() == 2  # entry re-keyed in place
    assert oldRecord.getKeyVersion() == 1
    assert oldRecord.getStatus() == KeyStatus.RETIRED

    decrypted = keyManager.decryptFile(encrypted, user.getPrivateKey(), keyManager.getKeyRecord())
    assert decrypted.getData() == "entry encrypted under key v1"

def test_IdenticalFile_afterCypher():
    keyManager = KeyManager()
    user = make_user()

    keyManager.generateKeyRecord(user)
    file = make_file(data="identical content")

    encrypted1 = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())
    encrypted2 = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())

    decrypted1 = keyManager.decryptFile(encrypted1, user.getPrivateKey(), keyManager.getKeyRecord())
    decrypted2 = keyManager.decryptFile(encrypted2, user.getPrivateKey(), keyManager.getKeyRecord())

    assert decrypted1.getData() == decrypted2.getData() == "identical content"
    assert file.getData() == decrypted1.getData() == decrypted2.getData()

def test_generateRecoveryCode_can_unwrap_and_decrypt_without_the_passphrase():
    keyManager = KeyManager()
    user = make_user(privateKey="original passphrase")
    keyManager.generateKeyRecord(user)
    file = make_file(data="entry readable via recovery code")
    encrypted = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())

    keyRecord, recoveryCode = keyManager.generateMasterKey(user)

    assert isinstance(recoveryCode, str)
    assert len(recoveryCode) > 0
    # The recovery code alone (no passphrase at all) can unwrap the dataKey.
    dataKeyViaRecovery = keyManager.compareRecoveryCodes(keyRecord, recoveryCode)
    dataKeyViaPassphrase = keyManager.compareKeys(keyRecord, user.getPrivateKey())
    assert dataKeyViaRecovery == dataKeyViaPassphrase

def test_recoverWithCode_resets_passphrase_and_journal_entries_still_decrypt():
    keyManager = KeyManager()
    user = make_user(privateKey="forgotten passphrase")
    keyManager.generateKeyRecord(user)
    file = make_file(data="entry from before the passphrase was forgotten")
    encrypted = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())
    _, recoveryCode = keyManager.generateMasterKey(user)

    oldKeyVersion = keyManager.getKeyRecord().getKeyVersion()
    _, newPassphrase = keyManager.recoverWithMasterKey(user, recoveryCode)

    assert user.getPrivateKey() == newPassphrase
    assert keyManager.getKeyRecord().getKeyVersion() == oldKeyVersion  # re-wrapped in place, not rotated

    decrypted = keyManager.decryptFile(encrypted, user.getPrivateKey(), keyManager.getKeyRecord())
    assert decrypted.getData() == "entry from before the passphrase was forgotten"

## Edge Cases

def test_getCurrentKeyVersion_defaults_to_zero_before_any_key():
    keyManager = KeyManager()
    assert keyManager.getCurrentKeyVersion() == 0

def test_decryptFile_wrong_passphrase_raises_CorruptedEntryError():
    keyManager = KeyManager()
    user = make_user()
    keyManager.generateKeyRecord(user)
    file = make_file(data="sensitive")

    encrypted = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())

    with pytest.raises(CorruptedEntryError):
        keyManager.decryptFile(encrypted, "wrong passphrase", keyManager.getKeyRecord())

def test_decryptFile_tampered_ciphertext_raises_CorruptedEntryError():
    keyManager = KeyManager()
    user = make_user()
    keyManager.generateKeyRecord(user)
    file = make_file(data="sensitive")

    encrypted = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())
    tampered = bytearray(encrypted.getCyphertext())
    tampered[-1] ^= 0xFF  # flip a bit to invalidate the AES-GCM auth tag
    encrypted.setCyphertext(bytes(tampered))

    with pytest.raises(CorruptedEntryError):
        keyManager.decryptFile(encrypted, user.getPrivateKey(), keyManager.getKeyRecord())

def test_rotateKey_with_no_previous_key_just_generates_first_key():
    keyManager = KeyManager()
    user = make_user()
    adapter = FakeJournalDBAdapter()

    record = keyManager.generateKeyRecord(user, adapter)
    oldRecord = keyManager.previousKey

    assert record.getKeyVersion() == 1
    assert oldRecord is None  # nothing existed to retire
    assert adapter.entries == []

def test_generateRecoveryCode_without_an_existing_key_raises_CorruptedEntryError():
    keyManager = KeyManager()
    user = make_user()

    with pytest.raises(CorruptedEntryError):
        keyManager.generateMasterKey(user)

def test_recoverWithCode_without_a_recovery_code_ever_generated_raises_CorruptedEntryError():
    keyManager = KeyManager()
    user = make_user()
    keyManager.generateKeyRecord(user)

    with pytest.raises(CorruptedEntryError):
        keyManager.recoverWithMasterKey(user, "some code nobody ever generated")

def test_recoverWithCode_wrong_code_raises_CorruptedEntryError():
    keyManager = KeyManager()
    user = make_user()
    keyManager.generateKeyRecord(user)
    keyManager.generateMasterKey(user)
    oldPassphrase = user.getPrivateKey()

    with pytest.raises(CorruptedEntryError):
        keyManager.recoverWithMasterKey(user, "definitely the wrong code")

    # Nothing should have changed on a failed recovery attempt.
    assert user.getPrivateKey() == oldPassphrase

def test_recoverWithCode_invalidates_the_consumed_code_one_time_use():
    keyManager = KeyManager()
    user = make_user()
    keyManager.generateKeyRecord(user)
    _, recoveryCode = keyManager.generateMasterKey(user)

    keyManager.recoverWithMasterKey(user, recoveryCode)

    # The same code cannot be reused a second time.
    with pytest.raises(CorruptedEntryError):
        keyManager.recoverWithMasterKey(user, recoveryCode)

# EncryptedFile tests


def test_EncryptedFile_is_a_File_and_StorageNode():
    encryptedFile = EncryptedFile()
    assert isinstance(encryptedFile, File)
    assert isinstance(encryptedFile, StorageNode)

def test_EncryptedFile_fields():
    encryptedFile = EncryptedFile()
    encryptedFile.setName("2026-10-30")
    encryptedFile.setCyphertext(b"\x01\x02\x03")
    encryptedFile.setKeyVersion(2)

    assert encryptedFile.getName() == "2026-10-30"
    assert encryptedFile.getCyphertext() == b"\x01\x02\x03"
    assert encryptedFile.getKeyVersion() == 2
    assert encryptedFile.getData() == ""  # plaintext data is never populated on EncryptedFile

## Edge Cases

def test_EncryptedFile_has_no_redundant_fileName_field():
    encryptedFile = EncryptedFile()
    assert not hasattr(encryptedFile, "fileName")  # name/getName() already cover this

# EncryptionManager tests

def test_EncryptionManager_encrypt():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()
    file = make_file(data="my private journal entry")

    encryptedFile = encryptionManager.Encrypt(file, user)

    assert isinstance(encryptedFile, EncryptedFile)
    assert encryptedFile in journalAdapter.entries  # persisted to the journal DB
    assert b"my private journal entry" not in encryptedFile.getCyphertext()
    # The key used to encrypt should also have been persisted, for later decryption.
    assert keyRecordAdapter.get(user.getUsername(), encryptedFile.getKeyVersion()) is not None

def test_Encrypt_does_not_rotate_key_on_every_call():
    # Encrypt() should reuse the current persistent key for every new entry
    # rather than rotating (and re-encrypting every past entry) on each call --
    # the "same key version across all entries" invariant holds for free since
    # the key only ever changes via an explicit updateJDB() rotation.
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()

    first = encryptionManager.Encrypt(make_file(data="entry one"), user)
    second = encryptionManager.Encrypt(make_file(data="entry two"), user)
    third = encryptionManager.Encrypt(make_file(data="entry three"), user)

    assert first.getKeyVersion() == second.getKeyVersion() == third.getKeyVersion()

def test_Encrypt_on_an_already_EncryptedFile_decrypts_first():
    # Passing an already-EncryptedFile back into Encrypt() (e.g. re-saving an
    # edited entry) must decrypt it first rather than blindly re-encrypting
    # its (empty) plaintext `data`, which would silently destroy the content.
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()

    encryptedFile = encryptionManager.Encrypt(make_file(data="original content"), user)

    reEncryptedFile = encryptionManager.Encrypt(encryptedFile, user)

    decrypted = encryptionManager.Decrypt(reEncryptedFile, user)
    assert decrypted.getData() == "original content"

def test_EncryptionManager_decrypt():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()
    file = make_file(data="round trip via EncryptionManager")

    encryptedFile = encryptionManager.Encrypt(file, user)
    decryptedFile = encryptionManager.Decrypt(encryptedFile, user)

    assert decryptedFile.getData() == file.getData()
    assert decryptedFile.getName() == file.getName()

def test_UpdateJournalFiles():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()
    file = make_file(data="entry encrypted before rotation")

    encryptedFile = encryptionManager.Encrypt(file, user)
    oldKeyVersion = encryptedFile.getKeyVersion()

    newKeyRecord = encryptionManager.generateEncryptKey(user)

    assert newKeyRecord.getKeyVersion() == oldKeyVersion + 1
    assert encryptedFile.getKeyVersion() == newKeyRecord.getKeyVersion()  # re-encrypted in place
    persistedRecord = keyRecordAdapter.get(user.getUsername(), newKeyRecord.getKeyVersion())
    assert persistedRecord is not None
    assert persistedRecord.getKeyVersion() == newKeyRecord.getKeyVersion()

    # The old key stays in KeyRecordDB (not deleted) but its RETIRED status
    # must be persisted too, so it can't be mistaken for still-active.
    oldPersistedRecord = keyRecordAdapter.get(user.getUsername(), oldKeyVersion)
    assert oldPersistedRecord is not None
    assert oldPersistedRecord.getStatus() == KeyStatus.RETIRED

    # The entry should still decrypt correctly after rotation.
    decryptedFile = encryptionManager.Decrypt(encryptedFile, user)
    assert decryptedFile.getData() == "entry encrypted before rotation"

def test_changePassphrase():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user(privateKey="old passphrase")
    file = make_file(data="entry encrypted before passphrase change")
    encryptedFile = encryptionManager.Encrypt(file, user)
    oldKeyVersion = encryptedFile.getKeyVersion()
    oldPersistedSalt = keyRecordAdapter.get(user.getUsername(), oldKeyVersion).getSalt()

    encryptionManager.knowResetPrivateKey(user, "old passphrase", encryptionManager._generateAndStoreEmailCode(user))

    oldPassphrase = "old passphrase"
    newPassphrase = user.getPrivateKey()
    assert newPassphrase != oldPassphrase
    # Passphrase change re-wraps in place -- same key version, no re-encryption needed.
    assert encryptedFile.getKeyVersion() == oldKeyVersion

    # KeyRecordDB should reflect the re-wrapped key (new persisted salt), and
    # decryption with the new passphrase should still work.
    persistedRecord = keyRecordAdapter.get(user.getUsername(), oldKeyVersion)
    assert persistedRecord.getSalt() != oldPersistedSalt
    decryptedFile = encryptionManager.Decrypt(encryptedFile, user)
    assert decryptedFile.getData() == "entry encrypted before passphrase change"

def test_setupSecurityQuestions_gates_changePassphrase():
    # Simulates: Eve has Bob's device/session and knows the passphrase (e.g.
    # saved in the browser), but doesn't know Bob's security answers.
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user(privateKey="old passphrase")
    encryptionManager.generateEncryptKey(user)
    encryptionManager.setupSecurityQuestions(user, {"What is your pet's name?": "Fluffy"})

    # Eve knows the real passphrase but not the security answer -- blocked.
    with pytest.raises(SecurityVerificationError):
        encryptionManager.knowResetPrivateKey(user, "old passphrase", encryptionManager._generateAndStoreEmailCode(user),
                                            {"What is your pet's name?": "wrong answer"})
    assert user.getPrivateKey() == "old passphrase"  # unchanged

    # Bob knows both -- succeeds.
    _, newPassphrase = encryptionManager.knowResetPrivateKey(user, "old passphrase", encryptionManager._generateAndStoreEmailCode(user),
                                        {"What is your pet's name?": "Fluffy"})
    assert user.getPrivateKey() == newPassphrase

def test_EncryptionManager_emailVerification_correct_code_is_one_time_use():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()

    code = encryptionManager._generateAndStoreEmailCode(user)

    assert encryptionManager.emailVerification(user, code)
    # One-time use: the same code cannot be reused a second time.
    assert not encryptionManager.emailVerification(user, code)

def test_EncryptionManager_emailVerification_wrong_code_returns_False_without_consuming():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()

    code = encryptionManager._generateAndStoreEmailCode(user)
    wrongCode = "000000" if code != "000000" else "111111"

    assert not encryptionManager.emailVerification(user, wrongCode)
    # Not consumed by a wrong guess -- the real code still works afterward.
    assert encryptionManager.emailVerification(user, code)

def test_EncryptionManager_emailVerification_expired_code_returns_False():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()

    code = encryptionManager._generateAndStoreEmailCode(user)
    user.getEmailVerificationCode()["expiresAt"] = datetime.now() - timedelta(seconds=1)

    assert not encryptionManager.emailVerification(user, code)

def test_EncryptionManager_emailVerification_without_a_code_ever_sent_returns_False():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()

    assert not encryptionManager.emailVerification(user, "123456")

def test_GenerateEncryptKey():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()

    keyRecord = encryptionManager.generateEncryptKey(user)

    assert keyRecord.getKeyVersion() == 1
    assert keyRecord.getUsername() == user.getUsername()
    persistedRecord = keyRecordAdapter.get(user.getUsername(), keyRecord.getKeyVersion())
    assert persistedRecord is not None
    assert persistedRecord.getKeyVersion() == keyRecord.getKeyVersion()

def test_EncryptionManager_generateRecoveryCode_persists_to_KeyRecordDB():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()
    encryptionManager.generateEncryptKey(user)

    _, recoveryCode = encryptionManager.generateRecoveryCode(user)

    assert isinstance(recoveryCode, str) and len(recoveryCode) > 0
    persistedRecord = keyRecordAdapter.get(user.getUsername(), encryptionManager.kM.getKeyRecord().getKeyVersion())
    assert persistedRecord.getRecoverySalt() is not None
    assert persistedRecord.getRecoveryEncryptedKey() is not None

def test_EncryptionManager_recoverWithCode_full_helpdesk_flow():
    # Simulates: user forgets their passphrase, but still has their saved
    # one-time recovery code. Support confirms identity out-of-band and the
    # app calls recoverWithCode -- old entries remain decryptable afterward.
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user(privateKey="forgotten passphrase")
    file = make_file(data="entry written before the passphrase was forgotten")
    encryptedFile = encryptionManager.Encrypt(file, user)
    _, recoveryCode = encryptionManager.generateRecoveryCode(user)

    _, newPassphrase = encryptionManager.recoverResetPrivateKey(user, recoveryCode, encryptionManager._generateAndStoreEmailCode(user))

    assert user.getPrivateKey() == newPassphrase
    decryptedFile = encryptionManager.Decrypt(encryptedFile, user)
    assert decryptedFile.getData() == "entry written before the passphrase was forgotten"

def test_EncryptionManager_Reprovision_last_resort_when_both_lost():
    # Simulates: both the passphrase AND the recovery code are lost. Old
    # entries are unrecoverable under the new key material, but are left in
    # place (no wipe) -- the user ends up with a fresh, working keypair (and
    # a fresh recovery code) afterward.
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user(privateKey="hopelessly forgotten passphrase")
    oldEntry = encryptionManager.Encrypt(make_file(data="old entry, now unrecoverable"), user)
    oldKeyVersion = oldEntry.getKeyVersion()
    oldPersistedSalt = keyRecordAdapter.get(user.getUsername(), oldKeyVersion).getSalt()

    newKeyRecord, newRecoveryCode, newPassphrase = encryptionManager.Reprovision(user, encryptionManager._generateAndStoreEmailCode(user))

    assert user.getPrivateKey() == newPassphrase
    assert journalAdapter.entries == [oldEntry]  # old (now-undecryptable) entries are left in place, not wiped
    assert isinstance(newRecoveryCode, str) and len(newRecoveryCode) > 0

    # Note: versioning restarts at 1 after discardKey() clears the in-memory
    # key, so the new key's version number may coincide with the old one --
    # what matters is the key MATERIAL is genuinely new.
    newPersistedRecord = keyRecordAdapter.get(user.getUsername(), newKeyRecord.getKeyVersion())
    assert newPersistedRecord is not None
    assert newPersistedRecord.getSalt() != oldPersistedSalt

    # The user can immediately journal again under the fresh key.
    newEntry = encryptionManager.Encrypt(make_file(data="new entry after reprovisioning"), user)
    decrypted = encryptionManager.Decrypt(newEntry, user)
    assert decrypted.getData() == "new entry after reprovisioning"

## Edge Cases

def test_EncryptionManager_decrypt_after_key_rotation_without_cached_key_uses_persisted_record():
    # Simulates decrypting in a fresh session (new KeyManager/EncryptionManager)
    # where the entry's original key is no longer cached in memory and must be
    # looked up from the keyRecordDBAdapter instead.
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    user = make_user()

    firstManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    file = make_file(data="entry from an earlier session")
    encryptedFile = firstManager.Encrypt(file, user)

    secondManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    decryptedFile = secondManager.Decrypt(encryptedFile, user)

    assert decryptedFile.getData() == "entry from an earlier session"

def test_EncryptionManager_decrypt_wrong_passphrase_raises_CorruptedEntryError():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user()
    file = make_file(data="sensitive")

    encryptedFile = encryptionManager.Encrypt(file, user)

    wrongUser = make_user(privateKey="wrong passphrase", username=user.getUsername())
    with pytest.raises(CorruptedEntryError):
        encryptionManager.Decrypt(encryptedFile, wrongUser)

def test_EncryptionManager_recoverWithCode_wrong_code_raises_CorruptedEntryError():
    journalAdapter = FakeJournalDBAdapter()
    keyRecordAdapter = FakeKeyRecordDBAdapter()
    encryptionManager = EncryptionManager(journalAdapter, keyRecordAdapter)
    user = make_user(privateKey="forgotten passphrase")
    encryptionManager.generateEncryptKey(user)
    encryptionManager.generateRecoveryCode(user)

    with pytest.raises(CorruptedEntryError):
        encryptionManager.recoverResetPrivateKey(user, "not the real recovery code", encryptionManager._generateAndStoreEmailCode(user))

# User tests

def test_User_getters_setters():
    user = User("alice", "alice@example.com")
    user.setPrivateKey("my passphrase")
    user.setPassword("hunter2")

    assert user.getUsername() == "alice"
    assert user.getEmail() == "alice@example.com"
    assert user.getPrivateKey() == "my passphrase"
    assert user.getPassword() == "hunter2"

## Edge Cases


# HelpDesk tests
# HelpDesk is a pure logic layer (no DB adapters at all -- see its module
# docstring), so it can be tested directly against a bare KeyManager, without
# any Fake*DBAdapter -- exactly the point of splitting logic from persistence.

def test_HelpDesk_knowResetPrivateKey_rewraps_key_in_place():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user(privateKey="old passphrase")
    keyManager.generateKeyRecord(user)
    originalSalt = keyManager.getKeyRecord().getSalt()
    originalVersion = keyManager.getKeyRecord().getKeyVersion()

    keyRecord, newPassphrase = helpDesk.knowResetPrivateKey(user, "old passphrase")

    assert user.getPrivateKey() == newPassphrase
    assert keyRecord.getKeyVersion() == originalVersion  # re-wrapped in place, not rotated
    assert keyRecord.getSalt() != originalSalt

def test_HelpDesk_knowResetPrivateKey_preserves_dataKey_for_existing_entries():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user(privateKey="old passphrase")
    keyManager.generateKeyRecord(user)
    file = make_file(data="entry encrypted before passphrase change")
    encrypted = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())

    helpDesk.knowResetPrivateKey(user, "old passphrase")

    decrypted = keyManager.decryptFile(encrypted, user.getPrivateKey(), keyManager.getKeyRecord())
    assert decrypted.getData() == "entry encrypted before passphrase change"

def test_HelpDesk_setupSecurityQuestions_stores_verifiable_hashed_answers():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user()

    helpDesk.setupSecurityQuestions(user, {"What is your pet's name?": "Fluffy"})

    assert "What is your pet's name?" in user.getSecurityQuestions()
    # Plaintext answer is never stored -- only a salted hash.
    record = user.getSecurityQuestions()["What is your pet's name?"]
    assert record["answerHash"] != b"Fluffy"
    assert helpDesk.verifySecurityAnswers(user, {"What is your pet's name?": "Fluffy"})
    assert not helpDesk.verifySecurityAnswers(user, {"What is your pet's name?": "wrong"})

def test_HelpDesk_generateRecoveryCode_returns_usable_keyRecord_and_code():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user()
    keyManager.generateKeyRecord(user)

    keyRecord, recoveryCode = helpDesk.generateRecoveryCode(user)

    assert isinstance(recoveryCode, str) and len(recoveryCode) > 0
    # The recovery code alone (no passphrase at all) can unwrap the same dataKey.
    dataKeyViaRecovery = keyManager.compareRecoveryCodes(keyRecord, recoveryCode)
    dataKeyViaPassphrase = keyManager.compareKeys(keyRecord, user.getPrivateKey())
    assert dataKeyViaRecovery == dataKeyViaPassphrase

def test_HelpDesk_recoverResetPrivateKey_preserves_dataKey_for_existing_entries():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user(privateKey="forgotten passphrase")
    keyManager.generateKeyRecord(user)
    file = make_file(data="entry from before the passphrase was forgotten")
    encrypted = keyManager.encryptFile(file, keyManager.getKeyRecord(), user.getPrivateKey())
    _, recoveryCode = helpDesk.generateRecoveryCode(user)

    _, newPassphrase = helpDesk.recoverResetPrivateKey(user, recoveryCode)

    assert user.getPrivateKey() == newPassphrase
    decrypted = keyManager.decryptFile(encrypted, user.getPrivateKey(), keyManager.getKeyRecord())
    assert decrypted.getData() == "entry from before the passphrase was forgotten"

def test_HelpDesk_reprovision_produces_genuinely_new_key_material():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user(privateKey="hopelessly forgotten passphrase")
    keyManager.generateKeyRecord(user)
    oldDataKey = keyManager.compareKeys(keyManager.getKeyRecord(), user.getPrivateKey())

    keyRecord, recoveryCode, newPassphrase = helpDesk.reprovision(user)

    assert user.getPrivateKey() == newPassphrase
    newDataKey = keyManager.compareKeys(keyRecord, user.getPrivateKey())
    assert newDataKey != oldDataKey  # genuinely new key material, not just re-wrapped
    assert isinstance(recoveryCode, str) and len(recoveryCode) > 0
    # The fresh recovery code works against the fresh key too.
    assert keyManager.compareRecoveryCodes(keyRecord, recoveryCode) == newDataKey

## Edge Cases

def test_HelpDesk_knowResetPrivateKey_wrong_old_passphrase_raises_CorruptedEntryError():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user(privateKey="old passphrase")
    keyManager.generateKeyRecord(user)

    with pytest.raises(CorruptedEntryError):
        helpDesk.knowResetPrivateKey(user, "wrong passphrase")

    assert user.getPrivateKey() == "old passphrase"  # unchanged on failure

def test_HelpDesk_verifySecurityAnswers_wrong_answer_returns_False():
    # The identity gate now lives in EncryptionManager.verifyIdentity (which
    # calls this before ever reaching HelpDesk.knowResetPrivateKey) -- this
    # verifies HelpDesk's half of that contract in isolation.
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user(privateKey="old passphrase")
    helpDesk.setupSecurityQuestions(user, {"What is your pet's name?": "Fluffy"})

    assert not helpDesk.verifySecurityAnswers(user, {"What is your pet's name?": "wrong answer"})

def test_HelpDesk_verifySecurityAnswers_missing_answer_returns_False():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user(privateKey="old passphrase")
    helpDesk.setupSecurityQuestions(user, {"What is your pet's name?": "Fluffy"})

    assert not helpDesk.verifySecurityAnswers(user, {})  # no answers at all

def test_HelpDesk_generateRecoveryCode_without_existing_key_raises_CorruptedEntryError():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user()

    with pytest.raises(CorruptedEntryError):
        helpDesk.generateRecoveryCode(user)

def test_HelpDesk_recoverResetPrivateKey_without_a_code_ever_generated_raises_CorruptedEntryError():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user()
    keyManager.generateKeyRecord(user)

    with pytest.raises(CorruptedEntryError):
        helpDesk.recoverResetPrivateKey(user, "some code nobody ever generated")

def test_HelpDesk_recoverResetPrivateKey_wrong_code_raises_CorruptedEntryError():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user()
    keyManager.generateKeyRecord(user)
    helpDesk.generateRecoveryCode(user)

    with pytest.raises(CorruptedEntryError):
        helpDesk.recoverResetPrivateKey(user, "definitely the wrong code")

def test_HelpDesk_recoverResetPrivateKey_invalidates_the_consumed_code_one_time_use():
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user()
    keyManager.generateKeyRecord(user)
    _, recoveryCode = helpDesk.generateRecoveryCode(user)

    helpDesk.recoverResetPrivateKey(user, recoveryCode)

    # The same code cannot be reused a second time.
    with pytest.raises(CorruptedEntryError):
        helpDesk.recoverResetPrivateKey(user, recoveryCode)

def test_HelpDesk_reprovision_with_no_prior_key_still_succeeds():
    # Edge case: a user who never had a key yet (e.g. account provisioned but
    # never actually used) still gets a fresh, working key and recovery code.
    keyManager = KeyManager()
    helpDesk = HelpDesk(keyManager)
    user = make_user(privateKey="forgotten before ever being used")

    keyRecord, recoveryCode, newPassphrase = helpDesk.reprovision(user)

    assert user.getPrivateKey() == newPassphrase
    assert keyRecord.getKeyVersion() == 1
    assert isinstance(recoveryCode, str) and len(recoveryCode) > 0
