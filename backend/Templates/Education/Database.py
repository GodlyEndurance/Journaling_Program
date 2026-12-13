

'''
Database.py

1. Database connection for the Education DB
2. Uses DataManagement module for CRUD operations
3. By RQ12 of README of "Templates" folder, follow these for the files:

    1. Have a table of contents for a particular “book”. Allow the indexes to be linked to the particular section, chapter, heading, etc. Allow subheadings to be attached the particular heading. Allow sub-subheadings to be attached to the subheadings, etc.
    2. Each “book” will have its references be linked dynamically to another “book”
    3. Each “book”’s respective type of heading will also have a gist section.
    4. Ensure that there MUST be 1 gist section per respective type of heading (heading, subheading, etc.)
    5. Have a cited sources page
    6. Make it so that each “book” MUST be in a folder (root, etc.). 

    SPECIAL CASE: If it is a "report" file (look at RQ9 of README of "Templates" folder), 
        1. The FIRST gist must explain the preface, assumptions, and results/conclusions.
                Yes, this means that a "report" is essentially (everything of) a "book" but typically narrows the scope of the topic, with a gist in between sections.
        2. Ensure that there MUST be 1 gist section per respective type of heading (heading, subheading, etc.)

4. By RQ13 of README of "Templates" folder, follow the Trash Storage guidelines.
5. By RQ9 of README of "Templates" folder, follow the guidelines for the tags:

    Creation:
    1. (ANY DB) A folder cannot be tagged. That is, a folder will not be assigned any tag(s).
    6. (EDUCATION DB) A file can be tagged directly, either [Mutually exclusive] as "book", "discovery (lab) report", or "time report"
    7. (EDUCATION DB) Likewise, a file can be tagged with other tag(s) as well.
    5. (ANY DB) No duplicate tags (such that tag 2 cannot be created if it has the same name as tag 1)

    Editing:
    1. (ANY DB) The user should press "enter" or click "confirm" for whether they want to save the edit (the renaming) of the tag
    2. (ANY DB) To edit a tag, that means the user renames it. 
    3. (ANY DB) If the user edits a tag, all items corresponding to said tag must reflect the change in the tag's name.

6. By RQ11 of README of "Templates" folder, follow the guidelines for the columns of the following tables:

    For the files table, 
        1. It will contain sorting metrics: Date created (timestamp), Date modified (timestamp), Date favorited (timestamp), Size of the file 
        2. It will contain User ID (username)
        3. It will contain ID of file: Parent folder unique ID, parent folder name, favorite (y/n), Name of the file
        4. It will contain the security of the file: keyVersion, plaintext, and cyphertext (plaintext cell is mutually exclusive with cyphertext cell)

                        The reason why there is a size metric for the file is mainly because the files in the Education DB are intended to support putting images in.
        5. It will contain the tags: Name of the tag (a list)

    For the folders table, the columns shall be [User] (1) Username of the user; [Folder] (1) Name (ID) of the folder, (2) Unique folder ID, (3) Parent folder name (ID), (4) Parent folder unique ID, (5) Date created (timestamp), (6) Description of the folder, (7) Favorite (y/n), (8) date favorited

        1. The "root" folder is the topmost parent folder. It MUST be stored in the DB, with its unique ID, for continuity purposes.
        2. It will contain sorting metrics: name (ID); date created; favorite with filename or date created; date favorited

        Each "folder" entry includes all of the [User] and [Folder]

7. By RQ2 of README of "Templates" folder, follow the guidelines for user view

    1. (ANY DB) Hovering over a folder should display its description, (EDUCATION DB) allowing the user to be able to edit the description.
    2. (ANY DB) The user can access the file and read the cyphertext, so that they can ensure that they did encrypt it properly. The user can likewise decrypt it as well to see the data in said items.

8. By RQ3 of README of "Templates" folder, follow the guidelines for sorting files and folders.

    1. (ANY DB) Sort files by either: (1) filename (asc, dsc), (2) Date modified (asc, dsc), (3) Date created (asc, dsc), (4) favorites (priority first) with **either** filename (asc, dsc) **or** date favorited (asc, dsc)

    2. (EDUCATION DB) Sort folders by either: (1) filename (asc, dsc), (2) Date created (asc, dsc), (3) favorite with (1) or (2), (4) date favorited


9. By RQ4 of README of "Templates" folder, follow the guidelines for duplicating, moving, and favoriting files and folders.

    For duplicating,

        b. (EDUCATION DB) The files in any other folder can be duplicated, **BUT** the copied file must have "_copy(number of copy from said file)". 

            1. If you duplicate a file multiple times, the number reflects the number of times you have duplicated said file via the number inside "_copy(number)". For example, file1_copy(1) then file1_copy(2) and so on.
            2. If you duplicate a copy, it would be (e.g.,) file1_copy(1)_copy(1).

    For moving, 
        b. (EDUCATION DB) The user can move any file or folder for this template.


    For favoriting,
        f. (EDUCATION DB) The user can favorite folder(s) or file(s), but (c) applies.

        d. (ANY DB) It should be that if the user is in the favorites folder, and they click on said file to access it, when they go back (with the back arrow for the browser), they must be directed to the same favorites folder.


        c. (EDUCATION DB) Favoriting a file or folder does not make it go to the "favorites" folder. 

                        EDUCATION DB will be like Google Drive, where favoriting a file or folder does **NOT** mean it will go to the "favorites" folder. In fact, the system will not automatically create "favorites" folder - the user chooses to manually create it. Even then, favoriting a file or folder outside of the "favorites" folder does NOT make said file or folder displayed in the "favorites" folder as well.

        f. (EDUCATION DB) If you favorite a folder, the folder is favorited, not the file(s) or folder(s) in it. 

                        We isolate the favoriting of the  folder to said folder only, because the backend would take a long time to favorite other file(s) or folder(s) in said folder and display it to the frontend, compared to just isolating it.


10. By RQ5 of README of "Templates" folder, follow the guidelines for creating files and folders.
    For files, 
        2. (EDUCATION DB) In any folder, the file name must be unique for said folder. There are two options to creating a file: (1) creating a file and immediately asking for the name (not accessing it yet), or (2) creating a file and immediately going there, where the slightest input saves the file as "untitled(number)" and the user can rename it.

                If there isn't the slightest input for 2 case (2), then the file will not be saved as "untitled(number)". Note that "number" is a placeholder for the actual number, with the parentheses.

    For folders,
        5. (EDUCATION DB) The user can create any folder in any other folder. The uniqueness of the name of the folder(s) or file(s) must be preserved in said folder.


11. By RQ6 of README of "Templates" folder, follow the guidelines for deletion of files and folders.
    For files,
        2. (EDUCATION DB) When deleting a file, it will be placed in the "trash" folder for a grace period of 30 days.

    For folders,
        1. (EDUCATION DB) If neither (2) nor (3) apply, it will prompt whether the user wishes to delete the folder.
        2. (EDUCATION DB) If the folder stores some file(s), it will prompt that there are some file(s) in said folder, and if the user wishes to delete the folder and file(s) as well. 
        3. (EDUCATION DB) If the folder stores some folder(s), it will prompt that there are some folder(s) in said folder, and if the user wishes to delete the folder and subfolder(s) as well. 
        4. (EDUCATION DB) If both (2) and (3) apply, then it will prompt that there are some file(s) and folder(s) in said folder, and if the user wishes to delete the folder, file(s), and subfolder(s) as well. 
        5. (EDUCATION DB) If either (2), (3), or (4) is deleted, it will be saved in the trash folder for a grace period of 30 days.


12. By RQ7 of README of "Templates" folder, follow the guidelines for editing files and folders.

    For files, 
        1. (ANY DB) The user can edit any **content** in any file, regardless of the folder.
        3. (EDUCATION DB) The user can edit anything of a file (except its "date created" timestamp).

    For folder,
        1. (EDUCATION DB) The user can edit any **description** of the folder
        3. (EDUCATION DB) If the user edits the name of any folder with file(s) or folder(s) in it, the immediate file(s) or folder(s) directly attached to it (the parent name ID) must be adjusted to reflect the change in the folder's name.


13. By RQ8 of README of "Templates" folder, follow the guidelines for deletion and trash management.
    2. (EDUCATION DB) If the user deletes a file or folder, RQ6 applies, such that the folder and its lower file(s) and folder(s) will also be moved to this trash storage. 

                    The way to do this is by using the base folder's unique ID and finding in the DB for said unique ID (respective to the user's username) of other file(s) or folder(s) whose parent folder unique ID is the base folder's unique ID. Repeat this for the lower file(s) and folder(s) as well.

'''


