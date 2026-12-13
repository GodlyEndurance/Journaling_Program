'''
Tag.py

To reflect the guidelines and rules for managing tags in the journaling program.

Questions: 
1. Should you make the tags be shared across templates, or unique to each template? (TO REFLECT IN THE README OF TEMPLATES)
    Given that searching for some tag means you have to call all the DBs for said tag, it may be more convenient to share tags across templates.

2. Should tags have additional metadata, such as creation date?
    No. Tags should only have its name. 

3. Should there be child tags, or should all tags be flat in structure? (TO REFLECT IN THE README OF TEMPLATES)
    If there are child tags, then each tag must have its format be enforced consistently, where if it is a child tag, then tag1:: tag2, where tag2 is the child.

    a. If there are no child tags for tag1, then tag1 is simply tag1. 

    b. There can be up to an infinite number of nested child tags, as long as the format is consistently followed.

    c. To be clear, tag2's name should be tag1::tag2, where tag1 is its parents and such. Each child tag must include the full hierarchy in its name.

4. How should the tags be stored?
    Tags should be stored in a "tags" table. It should have its own DB for this, to avoid placing tags in a template's DB, which could lead to redundancy and inconsistency for future maintenance.

    There must be an extra column of what file is associated with for the respective tag (with the filename hierarchy directory (e.g., folder1/folder2/filename)).
        This is because if a TAG's name is edited, it would mean that all references to this tag in the associated files must be updated accordingly.
        It would take considerable effort to check every file for references to the tag and update them accordingly if the tag's name changes.

RQs
## {9. Tag Creation and Editing}

Creation:
1. (ANY DB) A folder cannot be tagged. That is, a folder will not be assigned any tag(s).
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




'''


class Tag:
    def __init__(self):
        self.name = ""
        self.associated_files = []  # list of files associated with this tag

    def setTagName(self, name):
        self.name = name

    def getName(self):
        return self.name

    def setAssociatedFiles(self, files):
        self.associated_files = files

    def getAssociatedFiles(self):
        return self.associated_files
   
    

    
    
