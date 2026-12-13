
Resource class(es):
1. KeyRecord (the one that stores the encrypted dataKey)
2. EncryptedFile
3. File (from StorageNode inside module DataManagement's Resource)

Manager/Bridge class(es):
1. EncryptionManager -> Encryption/decryption of file, and change symmetric key (using HelpDesk as authentication)
2. KeyManager (lower than (1)) –> what EncryptionManager tells it to do, whle also 

Transformer class(es):
1. Cypher –> Uses File to encrypt. Uses (KeyRecord, EncryptedFile) to decrypt.
2. HelpDesk –> Takes in inputs dependent on the respective case (3 cases): change symmetric Key

(For Template: Education)
The manager needs the database adapters. It also needs the particular file to be encrypted or decrypted. 

    To do so, the encrypted file must be addressed with its proper name. 
        To do that, the databaseAdapter simply needs to find the parent_folder's unique ID. 
        Then, it will look for the particular parent folder's unique ID and then the parent folder of said parent folder's unique ID.
        Each operation is O(1) because it is a lookup. Therefore, it will not take much time to process and retrieve.

    The reason why we do such procedure is because folder1's file1 can have the same name as folder2's file2's name. We have to make them unique somehow to distinctuate from one another. 