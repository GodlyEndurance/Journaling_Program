
'''
Database.py

1. Database connection for the Journaling DB
2. Uses DataManagement module for CRUD operations
3. By RQ9 of README of "Templates" folder, follow the guidelines for the tags:


    Creation:
    1. (ANY DB) A folder cannot be tagged. That is, a folder will not be assigned any tag(s).
    2. (JOURNAL DB, WORK DB) A file cannot be tagged directly. A file is indirectly tagged through the tag(s) of the particular item.
    3. (JOURNAL DB, WORK DB) Only the items within said file can be tagged. 
    4. (JOURNAL DB, WORK DB) The user can tag an item (inside a file) with ≥1 tag(s).
    5. (ANY DB) No duplicate tags (such that tag 2 cannot be created if it has the same name as tag 1)

    Editing:
    1. (ANY DB) The user should press "enter" or click "confirm" for whether they want to save the edit (the renaming) of the tag
    2. (ANY DB) To edit a tag, that means the user renames it. 
    3. (ANY DB) If the user edits a tag, all items corresponding to said tag must reflect the change in the tag's name.

4. By RQ1 and R10 of README of "Templates" folder, follow the guidelines for the columns of the following tables:


    For the entries table, the columns shall be 
        [User] (1) Username of the user; 
        [Entry] (1) Name (date) of the entry, (2) Type of entry (Y/M/W/D), (3) ID of the entry type, (4) Date created (timestamp), (5) Date modified (timestamp), (6) Parent folder name (ID), (7) Favorite, (8) Date favorited; 
        [Item] (1) the ID of each item, (2) the data of each item (plaintext), (3) the column (2) but encrypted; [KeyVersion] (1) the key version for the entry, [Tags] (1) Name of the tag (a list)

            [Item] (2) is mutually exclusive from (3), such that if (2) is not empty, then (3) is empty, and vice versa.

            Each "entry" includes all of the [User], [Entry], [Item], and [Key Version]

            [Entry] (3) is the iterative number of the most recent number. It ranges from 0 to "infinity". 

    For the folders table, the columns shall be 
        [User] (1) Username of the user; 
        [Folder] (1) Name (ID) of the folder, (2) Parent folder name (ID), (3) Date created (timestamp), (4) Description of the folder.

            1. The "root" folder is the topmost parent folder. It will not be stored in the DB, because there are only these fixed folders: "continuity", its subfolders, and the favorites folder.

            Each "folder" entry includes all of the [User] and [Folder]


5. By RQ2 of README of "Templates" folder, follow the guidelines for user view
    1. (ANY DB) Hovering over a folder should display its description, (JOURNAL DB, WORK DB) but the user cannot edit the description of a folder. 
    2. (ANY DB) The user can access the file and read the cyphertext, so that they can ensure that they did encrypt it properly. The user can likewise decrypt it as well to see the data in said items.

6. By RQ3 of README of "Templates" folder, follow the guidelines for sorting files and folder
    1. (ANY DB) Sort files by either: (1) filename (asc, dsc), (2) Date modified (asc, dsc), (3) Date created (asc, dsc), (4) favorites (priority first) with **either** filename (asc, dsc) **or** date favorited (asc, dsc)
    3. (JOURNAL DB, WORK DB) Folders can only be sorted by file name (asc,dsc). For "continuity" subfolders, it must be arranged in an D/W/M/Y order.

7. By RQ4 of README of "Templates" folder, follow the guidelines for duplicating, moving, and favoriting files and folders
    For duplicating,

        a. (JOURNAL DB, WORK DB) The user CANNOT duplicate any file nor folder for these 2 templates.

    For moving, 
        a. (JOURNAL DB, WORK DB) The user cannot move anything for these 2 templates.

    For favoriting,
        a. (JOURNAL DB, WORK DB) Only files can be favorited.

        b. (JOURNAL DB, WORK DB) Files favorited does **NOT** mean they are duplicated. They have a "favorite" column (RQ1, RQ10, RQ11) such that if it is a favorite, then it also is in the "favorites" folder. If a file is favorited, then it can be in 2 places at the same time. This applies to all files in their respective folder, including the "continuity" folder. 
        d. (ANY DB) It should be that if the user is in the favorites folder, and they click on said file to access it, when they go back (with the back arrow for the browser), they must be directed to the same favorites folder.

        e. (JOURNAL DB, WORK DB) The user cannot edit any name in the "favorites" folder nor "continuity" folder and its subfolders


8. By RQ5 of README of "Templates" folder, follow the guidelines for creating files and folders

    For files, 
        1. (JOURNAL DB, WORK DB) In the subfolders of the "continuity" folder, the user can only create **ONE** file with their respective date, such that all filenames in said subfolder is unique. 
        2. (EDUCATION DB) In any folder, the file name must be unique for said folder. There are two options to creating a file: (1) creating a file and immediately asking for the name (not accessing it yet), or (2) creating a file and immediately going there, where the slightest input saves the file as "untitled(number)" and the user can rename it.

        3. (JOURNAL DB, WORK DB) In any folder, the file name must be unique for said folder. There are two options to creating a file:
            a. Case (1) is about asking for the respective name (date) the user wishes to put in AND the type of entry, where the system will automatically output the most recent ID of the entry (according to the type of entry) AND the user CANNOT modify that output, since it is to enforce uniqueness. 
            b. Case (2) does not automatically save it UNTIL the user puts in the date and the type of entry, to specify the entry number.

    For folders,
        1. (JOURNAL DB, WORK DB) The user cannot create any folder(s) in the "continuity" folders nor its (entry type) subfolders. 
        2. (JOURNAL DB, WORK DB) The user cannot create any folder(s) in the "favorites" folder. 
        3. (JOURNAL DB, WORK DB) The user cannot create a "continuity" folder nor a "favorites" folder in the "root" folder directory. That is, no duplicates of said folders.
        4. (JOURNAL DB, WORK DB) In fact, the user cannot create any folders. 

                The reason why the user cannot create any folders is to enforce the cleanliness or organization of the file system.
                
                We will use "tags" in place of creating folders. Refer to RQ9 for more details.

        5. (EDUCATION DB) The user can create any folder in any other folder. The uniqueness of the name of the folder(s) or file(s) must be preserved in said folder.


9. By RQ6 of README of "Templates" folder, follow the guidelines for deleting files and folders
    For files and folders,
        1. (JOURNAL DB, WORK DB) No file nor folder can be deleted (because it is in the continuity folder).

10. By RQ7 of README of "Templates" folder, follow the guidelines for 
    For files, 
        1. (ANY DB) The user can edit any **content** in any file, regardless of the folder.
        2. (JOURNAL DB, WORK DB) The user can edit the name of any file that is in the "continuity" folder. 

                        When you edit the filename, the new filename must be unique to the continuity folder. 

                        So if the user is (RQ5, file: (3): case (2)) trying to save the file but the file's name (date) is the same as another file's name, the user can simply put the date at some unique date (based on YYYY), change the other file's name (date) to another date, and then put the respective date for the OG file's name (date).
        

    For folder,
        1. (JOURNAL DB, WORK DB) The user cannot edit any "description" nor "name" of any folder

11. By RQ8 of README of "Templates" folder, follow the guidelines for ...
    1. (ANY DB) If the file or folder is directly attached to the "root" folder, the file or folder's parent name (ID) is the "root" folder. 
    2. (JOURNAL DB, WORK DB) The "favorites" folder and "continuity" folder are directly attached to the "root" folder.
    3. (JOURNAL DB, WORK DB) The (entry type) folders within the "continuity" folder has its parent folder's name (ID) as "continuity"


'''