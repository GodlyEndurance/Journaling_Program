# Requirements:

**NOTE: "Unique" (in this case) means "unique to the respective user"**

**NOTE(1): The templates are Journal, Work, and Education, corresponding to their respective DBs**

**NOTE(2): Only the Education template will have folder(s) (alongside file(s)) as favorites, where being favorited will not make the system display said file in the "favorites" folder at all.**

## {1. Journaling Database Columns}

Addendum: This is **NOT** the Work DB, Education DB, nor keyRecord DB. 

For the entries table, the columns shall be [User] (1) Username of the user; [Entry] (1) Name (date) of the entry, (2) Type of entry (Y/M/W/D), (3) ID of the entry type, (4) Date created (timestamp), (5) Date modified (timestamp), (6) Parent folder name (ID), (7) Favorite, (8) Date favorited; [Item] (1) the ID of each item, (2) the data of each item (plaintext), (3) the column (2) but encrypted; [KeyVersion] (1) the key version for the entry, [Tags] (1) Name of the tag (a list)

        [Item] (2) is mutually exclusive from (3), such that if (2) is not empty, then (3) is empty, and vice versa.

        Each "entry" includes all of the [User], [Entry], [Item], and [Key Version]

        [Entry] (3) is the iterative number of the most recent number. It ranges from 0 to "infinity". 

For the folders table, the columns shall be [User] (1) Username of the user; [Folder] (1) Name (ID) of the folder, (2) Parent folder name (ID), (3) Date created (timestamp), (4) Description of the folder.

        1. The "root" folder is the topmost parent folder. It will not be stored in the DB, because there are only these fixed folders: "continuity", its subfolders, and the favorites folder.

        Each "folder" entry includes all of the [User] and [Folder]


## {10. Work DB} 

For the files (entries) table, it reflects the same as the Journal DB (RQ1)

For the folders table, likewise (RQ1).


## {11. Education DB} (Later)

For its functionality, refer to RQ12. (Including the fact that ANY file must have a parent folder ID and parent folder unique ID)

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

**Justification for folder storage** This allows us to recursively look through the parent folder and its parent folder. This is done by ensuring that uniqueness is preserved, as the folder names can conflict at different levels, including its parent folder. A real-world example of this is some game's userID. They make a userID because server A and some other server(s) B may have the same name. Hence, to separate them distinctively, we assign a unique number. 

        Make sure that the files table looks through the folders table for the unique ID. The reason this works is because when a user creates a file in said folder, the folder must have some parent folder. The root folder is unique. This means that any folder or file is unique (in name) for the "root" directory as well. So even if branch 1 has the same names as branch 2 for its elements, its top element's name will always be unique, because it connects to the root, which ensures that the file(s) and folder(s) are unique. 

        Therefore, if we iteratively add some folders, each folder will be assigned the higher folder's unique ID as the parent folder unique ID (and consequently the higher folder assigned with its higher folder's unique ID as its parent folder unique ID), in a top-to-bottom approach, such that we will eventually get the unique name of the particular folder in the root. So, essentially, because this is done iteratively from top to bottom, this method works for the unique ID.

        (UPDATE): We will allow the use of folder unique ID, but this will only apply for the Education DB. This means that the Journal DB does **NOT** have the additional columns within Education DB (RQ11)


## {2. User View}

1. (ANY DB) Hovering over a folder should display its description, (EDUCATION DB) allowing the user to be able to edit the description. (JOURNAL DB, WORK DB) The user cannot edit the description of a folder. 
2. (ANY DB) The user can access the file and read the cyphertext, so that they can ensure that they did encrypt it properly. The user can likewise decrypt it as well to see the data in said items.


## {3. Node Sort}
1. (ANY DB) Sort files by either: (1) filename (asc, dsc), (2) Date modified (asc, dsc), (3) Date created (asc, dsc), (4) favorites (priority first) with **either** filename (asc, dsc) **or** date favorited (asc, dsc)

2. (EDUCATION DB) Sort folders by either: (1) filename (asc, dsc), (2) Date created (asc, dsc), (3) favorite with (1) or (2), (4) date favorited
3. (JOURNAL DB, WORK DB) Folders can only be sorted by file name (asc,dsc). For "continuity" subfolders, it must be arranged in an D/W/M/Y order.

## {4. Rules concerning Moving, Duplicating, and Favoriting}

For duplicating,

a. (JOURNAL DB, WORK DB) The user CANNOT duplicate any file nor folder for these 2 templates.

b. (EDUCATION DB) The files in any other folder can be duplicated, **BUT** the copied file must have "_copy(number of copy from said file)". 

    1. If you duplicate a file multiple times, the number reflects the number of times you have duplicated said file via the number inside "_copy(number)". For example, file1_copy(1) then file1_copy(2) and so on.
    2. If you duplicate a copy, it would be (e.g.,) file1_copy(1)_copy(1).

For moving, 
a. (JOURNAL DB, WORK DB) The user cannot move anything for these 2 templates.
b. (EDUCATION DB) The user can move any file or folder for this template.



For favoriting,
a. (JOURNAL DB, WORK DB) Only files can be favorited.
f. (EDUCATION DB) The user can favorite folder(s) or file(s), but (c) applies.

b. (JOURNAL DB, WORK DB) Files favorited does **NOT** mean they are duplicated. They have a "favorite" column (RQ1, RQ10, RQ11) such that if it is a favorite, then it also is in the "favorites" folder. If a file is favorited, then it can be in 2 places at the same time. This applies to all files in their respective folder, including the "continuity" folder. 
d. (ANY DB) It should be that if the user is in the favorites folder, and they click on said file to access it, when they go back (with the back arrow for the browser), they must be directed to the same favorites folder.


c. (EDUCATION DB) Favoriting a file or folder does not make it go to the "favorites" folder. 

                EDUCATION DB will be like Google Drive, where favoriting a file or folder does **NOT** mean it will go to the "favorites" folder. In fact, the system will not automatically create "favorites" folder - the user chooses to manually create it. Even then, favoriting a file or folder outside of the "favorites" folder does NOT make said file or folder displayed in the "favorites" folder as well.

e. (JOURNAL DB, WORK DB) The user cannot edit any name in the "favorites" folder nor "continuity" folder and its subfolders
f. (EDUCATION DB) If you favorite a folder, the folder is favorited, not the file(s) or folder(s) in it. 

                We isolate the favoriting of the  folder to said folder only, because the backend would take a long time to favorite other file(s) or folder(s) in said folder and display it to the frontend, compared to just isolating it.

## {5. Rules concerning Creating Nodes}

For files, 
1. (JOURNAL DB, WORK DB) In the subfolders of the "continuity" folder, the user can only create **ONE** file with their respective date, such that all filenames in said subfolder is unique. 
2. (EDUCATION DB) In any folder, the file name must be unique for said folder. There are two options to creating a file: (1) creating a file and immediately asking for the name (not accessing it yet), or (2) creating a file and immediately going there, where the slightest input saves the file as "untitled(number)" and the user can rename it.

        If there isn't the slightest input for 2 case (2), then the file will not be saved as "untitled(number)". Note that "number" is a placeholder for the actual number, with the parentheses.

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

## {6. Deleting Nodes}

For files,
1. (JOURNAL DB, WORK DB) No file nor folder can be deleted (because it is in the continuity folder).
2. (EDUCATION DB) When deleting a file, it will be placed in the "trash" folder for a grace period of 30 days.

For folders,
1. (EDUCATION DB) If neither (2) nor (3) apply, it will prompt whether the user wishes to delete the folder.
2. (EDUCATION DB) If the folder stores some file(s), it will prompt that there are some file(s) in said folder, and if the user wishes to delete the folder and file(s) as well. 
3. (EDUCATION DB) If the folder stores some folder(s), it will prompt that there are some folder(s) in said folder, and if the user wishes to delete the folder and subfolder(s) as well. 
4. (EDUCATION DB) If both (2) and (3) apply, then it will prompt that there are some file(s) and folder(s) in said folder, and if the user wishes to delete the folder, file(s), and subfolder(s) as well. 
5. (EDUCATION DB) If either (2), (3), or (4) is deleted, it will be saved in the trash folder for a grace period of 30 days.

## {7. Editing Nodes}

For files, 
1. (ANY DB) The user can edit any **content** in any file, regardless of the folder.
2. (JOURNAL DB, WORK DB) The user can edit the name of any file that is in the "continuity" folder. 

                When you edit the filename, the new filename must be unique to the continuity folder. 

                So if the user is (RQ5, file: (3): case (2)) trying to save the file but the file's name (date) is the same as another file's name, the user can simply put the date at some unique date (based on YYYY), change the other file's name (date) to another date, and then put the respective date for the OG file's name (date).
3. (EDUCATION DB) The user can edit anything of a file (except its "date created" timestamp).
 

For folder,
1. (EDUCATION DB) The user can edit any **description** of the folder
2. (JOURNAL DB, WORK DB) The user cannot edit any "description" nor "name" of any folder
3. (EDUCATION DB) If the user edits the name of any folder with file(s) or folder(s) in it, the immediate file(s) or folder(s) directly attached to it (the parent name ID) must be adjusted to reflect the change in the folder's name.

## {8. Organization of file system}
1. (ANY DB) If the file or folder is directly attached to the "root" folder, the file or folder's parent name (ID) is the "root" folder. 
2. (JOURNAL DB, WORK DB) The "favorites" folder and "continuity" folder are directly attached to the "root" folder.
3. (JOURNAL DB, WORK DB) The (entry type) folders within the "continuity" folder has its parent folder's name (ID) as "continuity"



## {9. Tag Creation and Editing}

Creation:
1. (ANY DB) A folder cannot be tagged. That is, a folder will not be assigned any tag(s).
2. (JOURNAL DB, WORK DB) A file cannot be tagged directly. A file is indirectly tagged through the tag(s) of the particular item.
6. (EDUCATION DB) A file can be tagged directly, either [Mutually exclusive] as "book", "discovery (lab) report", or "time report"
7. (EDUCATION DB) Likewise, a file can be tagged with other tag(s) as well.
3. (JOURNAL DB, WORK DB) Only the items within said file can be tagged. 
4. (JOURNAL DB, WORK DB) The user can tag an item (inside a file) with ≥1 tag(s).
5. (ANY DB) No duplicate tags (such that tag 2 cannot be created if it has the same name as tag 1)

Editing:
1. (ANY DB) The user should press "enter" or click "confirm" for whether they want to save the edit (the renaming) of the tag
2. (ANY DB) To edit a tag, that means the user renames it. 
3. (ANY DB) If the user edits a tag, all items corresponding to said tag must reflect the change in the tag's name.

## {14. Tag Storage and Structure}

Storage:
1. Tags should be stored in a "tags" table. It should have its own DB for this, to avoid placing tags in a template's DB, which could lead to redundancy and inconsistency for future maintenance. 

                Given that searching for some tag means you have to call all the DBs for said tag, it may be more convenient to share tags across templates.

2. There must be an extra column of what file is associated with for the respective tag (with the filename hierarchy directory (e.g., folder1/folder2/filename)).
        This is because if a TAG's name is edited, it would mean that all references to this tag in the associated files must be updated accordingly.
        It would take considerable effort to check every file for references to the tag and update them accordingly if the tag's name changes.

        Furthermore, 
        if (JOURNAL DB, WORK DB) then the files must be found via its name. It must be marked with the particular template it is.
                E.g., file1.Journal, file2.Work, etc.
        if (Education DB), then the files must be found via its unique ID. It must be marked with the Education template.
                E.g., A191505.Education

        Yes, the child tag's name = the parent tags and the child tag's name. 
                When the user tries to rename it, the system MUST display the whole parent tags and child tag's name for said child tag name, to ensure whether the user wants the tag to be in said parent or another parent. 


Child tags:
If there are child tags, then each tag must have its format be enforced consistently, where if it is a child tag, then tag1:: tag2, where tag2 is the child.

a. If there are no child tags for tag1, then tag1 is simply tag1. 

b. There can be up to an infinite number of nested child tags, as long as the format is consistently followed.

c. To be clear, tag2's name should be tag1::tag2, where tag1 is its parents and such. Each child tag must include the full hierarchy in its name.






## {12. Education DB Contracted RQs}

1. Specify whether this is a “book”, “discovery(lab) report”, or a “time report” as one of the tags for the particular file.

                (1) If a "report" (either time or lab), all of the RQs below applies as well but also that the FIRST gist must explain the preface, assumptions, and results/conclusions.
                Yes, this means that a "report" is essentially (everything of) a "book" but typically narrows the scope of the topic.

**Structure of a book**
1. Have a table of contents for a particular “book”. Allow the indexes to be linked to the particular section, chapter, heading, etc. Allow subheadings to be attached the particular heading. Allow sub-subheadings to be attached to the subheadings, etc.
2. Each “book” will have its references be linked dynamically to another “book”
3. Each “book”’s respective type of heading will also have a gist section.
4. Ensure that there MUST be 1 gist section per respective type of heading (heading, subheading, etc.)
5. Have a cited sources page
6. Make it so that each “book” MUST be in a folder (root, etc.). 

**Functionality of a book**
1. The storageNode still applies. The tags will be applied.
2. Have the “book” able to allow users to make headings, subheadings, sub subheadings, etc. The max is 7. 
4. Allow searching for a tag, where it tells you what available tags are there based on your search dynamically (such that doing “ade” will output at least a tag that has “adept”.) Allow the user to state whether they want it in this folder, some specific folder, or all folders.  
5. Allow latex formatting or mathJax formatting and what not
6. Have it so that images are allowed. 


## {13. Trash Storage}
1. (JOURNAL DB, WORK DB) The user cannot delete any file; hence, there is no trash storage here. 
2. (EDUCATION DB) If the user deletes a file or folder, RQ6 applies, such that the folder and its lower file(s) and folder(s) will also be moved to this trash storage. 

                The way to do this is by using the base folder's unique ID and finding in the DB for said unique ID (respective to the user's username) of other file(s) or folder(s) whose parent folder unique ID is the base folder's unique ID. Repeat this for the lower file(s) and folder(s) as well.


