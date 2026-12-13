'''
HelpDesk.py
Handles help desk operations within the journaling program, such as assisting users with key recovery and account issues.

EncryptionManager is the orchestrator. For the symmetric key reset, it will call HelpDesk, and HelpDesk will use keyManager to do the operations.

MID manager (sub-facade for symmetric key reset operations)
'''
import os
import sys
import hmac

# config lives in the Journaling package, which has no package/path link to
# Security. Add it to sys.path so TEST_MODE can be checked here too.
_JOURNALING_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Journaling")
if _JOURNALING_DIR not in sys.path:
    sys.path.insert(0, _JOURNALING_DIR)

import config


class HelpDesk():
    def __init__(self, keyManager):
        self.kM = keyManager

    '''
    Contracted Operations:
    Section 3: Cases for changing private key (raw symmetric key)
        a. knowResetPrivateKey(user, supposedSymmetricKey)
        b. setupSecurityQuestions(user, questionAnswers: dict)
        c. generateRecoveryCode(user)

    TODO: Reflect RQ13 within README.md of this directory
    '''

    # ===================== SECTION 3: CASES for Changing private key (raw symmetric key) =====================
    # GET NEW PRIVATE KEY, THEN WILL DECRYPT AND THEN REENCRYPT ALL FILES
    # CASE 1: Helpdesk still needs to authenticate the user, since the attacker can potentially have access to the device and
    # the private key, but not the authentication credentials of the user. 
    # E.g., Eve uses Bob's physical device and Bob makes the cookies remember the account password, so Eve uses that
    # device to access Bob's account, but does not know Bob's security questions.
    # This is because the user may not remember their recovery code(s), which are needed for the recovery process.
    def knowResetPrivateKey(self, user, supposedSymmetricKey):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.knowResetPrivateKey ======")
        keyRecord, newSymmetricKey = self.kM.generateSymmetricKey(user, supposedSymmetricKey)
        if (config.TEST_MODE): print(f"====== End HelpDesk.knowResetPrivateKey ======\n")
        # newSymmetricKey must be shown to the user exactly once here and never logged/stored.
        return keyRecord, newSymmetricKey

    # CASE 1.A+
    # Sets up (or replaces) the user's security-question answers, now used by
    # EncryptionManager.verifyIdentity as part of the identity-verification
    # gate (security questions are no longer KeyManager's concern -- kM only
    # ever handles the raw symmetric-key/passphrase crypto). Answers are
    # hashed before storage -- plaintext answers are never persisted.
    def setupSecurityQuestions(self, user, questionAnswers: dict):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.setupSecurityQuestions ======")
        for question, answer in questionAnswers.items():
            salt = self.kM.Cypher.generateSalt()
            answerHash = self.hashSecurityAnswer(answer, salt)
            user.setSecurityAnswerHash(question, salt, answerHash)
        if (config.TEST_MODE): print(f"====== End HelpDesk.setupSecurityQuestions ======\n")

    @staticmethod
    def _normalizeAnswer(answer: str) -> str:
        return answer.strip().lower()

    def hashSecurityAnswer(self, answer: str, salt: bytes) -> bytes:
        # Cypher.hashPrivateKey doesn't exist -- generateWrappingKey is the
        # same Argon2id hash transform, just named for its other use case.
        return self.kM.Cypher.generateWrappingKey(salt, self._normalizeAnswer(answer))

    # Verifies a full set of candidate answers against the user's stored
    # security-question hashes (constant-time compare). If the user never
    # configured any security questions, this simply returns True (no gate in effect).
    # All configured questions must be answered correctly.
    def verifySecurityAnswers(self, user, candidateAnswers: dict) -> bool:
        storedQuestions = user.getSecurityQuestions()
        if not storedQuestions:
            return True
        candidateAnswers = candidateAnswers or {}
        for question, record in storedQuestions.items():
            candidate = candidateAnswers.get(question)
            if candidate is None:
                return False
            candidateHash = self.hashSecurityAnswer(candidate, record["salt"])
            if not hmac.compare_digest(candidateHash, record["answerHash"]):
                return False
        return True

    # CASE 1.B+: Recovery code displayed AFTER any change in private key
    # Recovery code (master key) setup: Generates this upon request while the user still knows their private key, and 
    # the user is responsible for storing it themselves.
    def generateRecoveryCode(self, user):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.generateRecoveryCode ======")
        keyRecord, recoveryCode = self.kM.generateMasterKey(user)
        if (config.TEST_MODE): print(f"====== End HelpDesk.generateRecoveryCode ======\n")
        # recoveryCode must be shown to the user exactly once here and never logged/stored.
        return keyRecord, recoveryCode

    # CASE 1.C+: (Optional) Phone verification set up
    # Allows the user to register a phone number for additional verification steps.
    def setupPhoneVerification(self, user, phoneNumber: str):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.setupPhoneVerification ======")
        user.setPhoneNumber(phoneNumber)
        if (config.TEST_MODE): print(f"====== End HelpDesk.setupPhoneVerification ======\n")

    # CASE 2: Helpdesk recovery path (using the recovery code)
    # GET THE NEW PRIVATE KEY, THEN WILL DECRYPT ALL FILES AND THEN REENCRYPT ALL FILES
    # resets the private key using the recovery code. One-time use. 
    # Calling recoverWithMasterKey invalidates the recovery code.
    # Note: the recovery code is given upfront to the user, treated as a master key, in case the private key is lost.
    # The user will then use this recovery code to get another private key.
    def recoverResetPrivateKey(self, user, recoveryCode):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.recoverResetPrivateKey ======")
        keyRecord, newSymmetricKey = self.kM.recoverWithMasterKey(user, recoveryCode)
        if (config.TEST_MODE): print(f"====== End HelpDesk.recoverResetPrivateKey ======\n")
        # newSymmetricKey must be shown to the user exactly once here and never logged/stored.
        return keyRecord, newSymmetricKey

    # CASE 3: Helpdesk recovery (last resort): both the private key and master key 
    # are lost, so the old dataKey is unrecoverable. 
    # Provisions a fresh key (and a fresh recovery code) under the new private key.
    # Old (now-undecryptable) journal entries/key records are intentionally left
    # in place -- no wipe is performed here or by the facade.
    # User will not be able to access previous entries without the old data key,
    # which is lost for good once the in-memory key is discarded below.
    def reprovision(self, user):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.reprovision ======")
        self.kM.discardKey()

        newSymmetricKey = self.kM.generateNewSymmetricKey()
        user.setPrivateKey(newSymmetricKey)
        # No journalDBAdapter here -- there is nothing left to re-encrypt
        # after a wipe, so a bare generateKeyRecord(user) is enough.
        keyRecord = self.kM.generateKeyRecord(user)
        _, recoveryCode = self.kM.generateMasterKey(user)

        if (config.TEST_MODE): print(f"====== End HelpDesk.reprovision ======\n")
        # recoveryCode and newSymmetricKey must be shown to the user exactly once here and never logged/stored.
        return keyRecord, recoveryCode, newSymmetricKey

