'''
HelpDesk.py
Handles help desk operations within the journaling program, such as assisting users with key recovery and account issues.

HelpDesk is a sub-facade (bridge) for the passphrase-reset/recovery subsystem:
it owns the LOGIC for Cases 1-3 by delegating to KeyManager, but it does NOT
touch any database directly -- EncryptionManager (the outer facade) owns all
persistence and orchestration, calling into HelpDesk for the crypto decisions
and then persisting whatever KeyRecord(s) come back.
'''
import os
import sys

# config lives in the Journaling package, which has no package/path link to
# Security. Add it to sys.path so TEST_MODE can be checked here too.
_JOURNALING_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Journaling")
if _JOURNALING_DIR not in sys.path:
    sys.path.insert(0, _JOURNALING_DIR)

import config


class HelpDesk():
    def __init__(self, keyManager):
        self.kM = keyManager

    # ===================== SECTION 3: CASES for Changing private key (raw symmetric key) =====================
    # CASE 1: Helpdesk still needs to authenticate the user, since the attacker can potentially have access to the device and
    # the private key, but not the authentication credentials of the user. 
    # E.g., Eve uses Bob's physical device and Bob makes the cookies remember the account password, so Eve uses that
    # device to access Bob's account, but does not know Bob's security questions.
    # This is because the user may not remember their recovery code(s), which are needed for the recovery process.
    def knowResetPrivateKey(self, user, oldPassphrase, newPassphrase, candidateAnswers: dict = None):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.knowResetPrivateKey ======")
        keyRecord = self.kM.changePassphrase(user, oldPassphrase, newPassphrase, candidateAnswers)
        if (config.TEST_MODE): print(f"====== End HelpDesk.knowResetPrivateKey ======\n")
        return keyRecord

    # CASE 1.A+
    # Sets up (or replaces) the user's security-question answers for the
    # changePassphrase defense-in-depth gate above. Answers are hashed before
    # storage -- plaintext answers are never persisted. Opt-in: if this is
    # never called, changePassphrase behaves exactly as before (no extra gate).
    def setupSecurityQuestions(self, user, questionAnswers: dict):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.setupSecurityQuestions ======")
        for question, answer in questionAnswers.items():
            salt = self.kM.Cypher.generateSalt()
            answerHash = self.kM.hashSecurityAnswer(answer, salt)
            user.setSecurityAnswerHash(question, salt, answerHash)
        if (config.TEST_MODE): print(f"====== End HelpDesk.setupSecurityQuestions ======\n")

    # CASE 1.B+: Recovery code displayed AFTER any change in private key
    # Recovery code (master key) setup: Generates this upon request while the user still knows their private key, and 
    # the user is responsible for storing it themselves.
    def generateRecoveryCode(self, user):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.generateRecoveryCode ======")
        keyRecord, recoveryCode = self.kM.generateMasterKey(user)
        if (config.TEST_MODE): print(f"====== End HelpDesk.generateRecoveryCode ======\n")
        # recoveryCode must be shown to the user exactly once here and never logged/stored.
        return keyRecord, recoveryCode

    # CASE 2: Helpdesk recovery path (using the recovery code)
    # resets the private key using the recovery code. One-time use. 
    # Calling recoverWithMasterKey invalidates the recovery code.
    # Note: the recovery code is given upfront to the user, treated as a master key, in case the private key is lost.
    # The user will then use this recovery code to get another private key.
    def recoverResetPrivateKey(self, user, recoveryCode, newPassphrase):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.recoverResetPrivateKey ======")
        keyRecord = self.kM.recoverWithMasterKey(user, recoveryCode, newPassphrase)
        if (config.TEST_MODE): print(f"====== End HelpDesk.recoverResetPrivateKey ======\n")
        return keyRecord

    # CASE 3: Helpdesk recovery (last resort): both the private key and master key 
    # are lost, so the old dataKey is unrecoverable. 
    # Provisions a fresh key (and a fresh recovery code) under the new private key.
    # The facade is responsible for wiping the old (now-undecryptable) journal
    # entries/key records BEFORE calling this -- HelpDesk only handles the
    # crypto side: discarding the old in-memory key and generating new ones.
    # User will not be able to access previous entries.
    def wipeAndReprovision(self, user, newPrivateKey):
        if (config.TEST_MODE): print(f"\n====== HelpDesk.wipeAndReprovision ======")
        self.kM.discardKey()

        user.setPrivateKey(newPrivateKey)
        # No journalDBAdapter here -- there is nothing left to re-encrypt
        # after a wipe, so a bare generateKeyRecord(user) is enough.
        keyRecord = self.kM.generateKeyRecord(user)
        _, recoveryCode = self.kM.generateMasterKey(user)

        if (config.TEST_MODE): print(f"====== End HelpDesk.wipeAndReprovision ======\n")
        # recoveryCode must be shown to the user exactly once here and never logged/stored.
        return keyRecord, recoveryCode

