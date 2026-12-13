'''
main.py

Entry point for the journaling program. Parses CLI arguments with argparse
and dispatches to e2e (the facade) -- main.py itself contains no business
logic, only argument parsing and a thin dispatch to the matching e2e method.
'''
import argparse
import shlex
import sys

from e2e import e2e, ENTRY_TYPES, SORT_METRICS

# argparse's default choices display is "{a,b,c}" in usage/help text; build
# "a/b/c" metavars instead so --metric/--entry-type read more clearly.
_METRIC_METAVAR = "/".join(SORT_METRICS.keys())
_ENTRY_TYPE_METAVAR = "/".join(ENTRY_TYPES.keys())

# Display-only mirror of e2e._entryRootForType's D/W/M/Y -> folder mapping,
# used purely for human-readable messages here (main.py never resolves
# folders itself -- that's still entirely e2e's job).
_ENTRY_TYPE_FOLDER_NAMES = {"D": "Pages", "W": "Chapters", "M": "Volumes", "Y": "Series"}


def _qaDictFromPairs(pairs):
    # argparse collects --qa QUESTION ANSWER (repeated) as a list of
    # [question, answer] pairs; turn that into the dict HelpDesk expects.
    if not pairs:
        return {}
    return {question: answer for question, answer in pairs}


# Shared by every command that identifies a single file via the three
# addressing modes (see e2e._resolveFile): (A) --entry-type/--entry-num/
# --name, (B) --favorite/--name, or (C) --path.
def _fileRefKwargs(args):
    return dict(entryType=args.entry_type, entryNum=args.entry_num, name=args.name,
                favorite=args.favorite, path=args.path)


def _addFileRefArgs(p):
    p.add_argument("--entry-type", choices=ENTRY_TYPES.keys(), metavar=_ENTRY_TYPE_METAVAR,
                    help="(A) File is inside Series/Volumes/Chapters/Pages -- always required for mode (A); "
                         "pair with --entry-num and/or --name (at least one of the two)")
    p.add_argument("--entry-num", type=int, help="(A) With --entry-type -- --name may be omitted if this alone "
                                                  "is unambiguous within that folder")
    p.add_argument("--name", help="(A) With --entry-type (and optionally --entry-num); (B) with --favorite; "
                                   "or (C) with --path (the filename -- can contain '/', e.g. a date like "
                                   "11/01/2026)")
    p.add_argument("--favorite", action="store_true", help="(B) Together with --name: file is inside Favorites")
    p.add_argument("--path", help="(C) Together with --name: path to the CONTAINING FOLDER only (e.g. "
                                   "Root/MyFolder), for anything not in Series/Volumes/Chapters/Pages or Favorites")


# ---- Each handler takes the parsed args and the live e2e instance, calls
# the matching e2e method, and prints a CLI-friendly result. ----

def _display_all(e, args):
    e.display_all(args.metric)

def _display_folder(e, args):
    e.display_folder(args.folder, args.metric)

def _display_file(e, args):
    e.display_file(**_fileRefKwargs(args))

def _list_entries(e, args):
    e.list_entries()

def _add_folder(e, args):
    folder = e.add_folder(args.name, args.target)
    print(f"Folder created: {folder.getName()}")

def _rename(e, args):
    e.rename(args.new_name, folderName=args.folder, **_fileRefKwargs(args))
    print(f"Renamed to: {args.new_name}")

def _move(e, args):
    node, wasDuplicated = e.move(args.target, **_fileRefKwargs(args))
    if wasDuplicated:
        print(f"Original stayed in place (Favorites/Continuity entries can't be moved out) -- "
              f"duplicated as {node.getName()!r} in {args.target!r} instead.")
    else:
        print(f"Moved {node.getName()!r} to {args.target!r}")

def _delete(e, args):
    e.delete(folderName=args.folder, **_fileRefKwargs(args))
    print("Deleted.")

def _toggle_favorite(e, args):
    file = e.toggle_favorite(**_fileRefKwargs(args))
    print(f"Toggled favorite status for: {file.getName()!r}")

def _duplicate_file(e, args):
    file = e.duplicate_file(**_fileRefKwargs(args))
    print(f"Duplicated as {file.getName()!r}")

def _undo(e, args):
    e.undo()
    print("Last action undone.")

def _create_page(e, args):
    file = e.create_page(args.name, args.entry_type, args.entry_num)
    # CreatePage silently no-ops (its own refusal message is gated behind
    # TEST_MODE, off by default) if a page with this name already exists in
    # that folder -- file.getParent() stays None in that case, since it was
    # never actually linked into the tree.
    if file.getParent() is not None:
        print(f"Page created: {file.getName()}")
    else:
        print(f"Page not created: a page named {file.getName()!r} already exists in the "
              f"{_ENTRY_TYPE_FOLDER_NAMES[args.entry_type]!r} entry folder.")

def _add_item(e, args):
    item = e.add_item(args.content, **_fileRefKwargs(args))
    print(f"Item added: {item.get_content()!r}")

def _edit_item(e, args):
    e.edit_item(args.position, args.content, **_fileRefKwargs(args))
    print(f"Item at position {args.position} edited.")

def _delete_item(e, args):
    e.delete_item(args.position, **_fileRefKwargs(args))
    print(f"Item at position {args.position} deleted.")

def _encrypt(e, args):
    encryptedFile = e.encrypt(**_fileRefKwargs(args), passphrase=args.passphrase)
    print(f"Encrypted {encryptedFile.getName()!r} (key version {encryptedFile.getKeyVersion()})")

def _decrypt(e, args):
    file = e.decrypt(**_fileRefKwargs(args), passphrase=args.passphrase, unlock=args.unlock)
    print(f"Decrypted content: {file.getData()!r}")
    if args.unlock:
        print(f"Unlocked: {file.getName()!r} is now plaintext in journal_db -- editable via add-item/edit-item/"
              "delete-item, until `encrypt` is run on it again.")

def _set_encrypt_choice(e, args):
    revertedCount = e.set_encrypt_choice(args.enabled, args.passphrase)
    state = "enabled" if args.enabled else "disabled"
    print(f"Encryption {state} for this user.")
    if revertedCount:
        print(f"Reverted {revertedCount} previously-encrypted entr{'y' if revertedCount == 1 else 'ies'} back to plaintext.")

def _generate_encrypt_key(e, args):
    keyRecord = e.generate_encrypt_key(args.passphrase)
    print(f"Key generated: version {keyRecord.getKeyVersion()}")

def _know_reset_private_key(e, args):
    keyRecord, newPassphrase = e.know_reset_private_key(args.old_passphrase, args.email_code)
    print("Passphrase changed.")
    print(f"New passphrase (shown once -- store it somewhere safe): {newPassphrase}")

def _setup_security_questions(e, args):
    e.setup_security_questions(_qaDictFromPairs(args.qa))
    print("Security questions configured.")

def _generate_recovery_code(e, args):
    recoveryCode = e.generate_recovery_code(args.passphrase)
    print(f"Recovery code (shown once -- store it somewhere safe): {recoveryCode}")

def _send_email_verification_code(e, args):
    e.send_email_verification_code()
    print("Verification code emailed.")

def _recover_reset_private_key(e, args):
    keyRecord, newPassphrase = e.recover_reset_private_key(args.recovery_code, args.email_code)
    print("Passphrase reset using recovery code.")
    print(f"New passphrase (shown once -- store it somewhere safe): {newPassphrase}")

def _wipe_and_reprovision(e, args):
    keyRecord, recoveryCode, newPassphrase = e.wipe_and_reprovision(args.email_code)
    print(f"Wiped and reprovisioned: new key version {keyRecord.getKeyVersion()}")
    print(f"New passphrase (shown once -- store it somewhere safe): {newPassphrase}")
    print(f"New recovery code (shown once -- store it somewhere safe): {recoveryCode}")

def _batch(e, args):
    if args.script == "-":
        lines = sys.stdin.readlines()
        source = "stdin"
    else:
        try:
            with open(args.script) as f:
                lines = f.readlines()
        except FileNotFoundError:
            print(f"Error: no such file: {args.script!r}. Create it first (one subcommand per line), "
                  "or pass '-' to pipe commands via stdin instead.")
            return
        source = args.script

    lineParser = buildBatchLineParser()
    ranCount = 0
    for lineNum, rawLine in enumerate(lines, start=1):
        line = rawLine.strip()
        if not line or line.startswith("#"):
            continue

        print(f"\n[{source}:{lineNum}] $ {line}")
        try:
            lineArgs = lineParser.parse_args(shlex.split(line))
        except SystemExit:
            # argparse calls sys.exit() on a parse error or -h -- stop the
            # batch here instead of letting the whole process die silently.
            print(f"Stopping batch: invalid command on line {lineNum}.")
            return
        try:
            lineArgs.func(e, lineArgs)
        except Exception as exc:
            print(f"Stopping batch: error on line {lineNum}: {exc}")
            return
        ranCount += 1

    print(f"\nBatch complete: ran {ranCount} command(s) from {source}.")


# NOTE: ALL functions from here on are using e2e's functions, like _findFolder and what not. See set_defaults(func= ...)
def buildParser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Journaling Program")
    parser.add_argument("--username", default="local-user",
                        help="Unique username identifying the current user (default: local-user). Scopes "
                             "user_db/journal_db/keyrecord_db rows -- see each subcommand's own -h for "
                             "whether it needs this. A username cannot be changed after registration.")
    parser.add_argument("--email", default="user@example.com",
                        help="Email address (default: user@example.com). Only used to register a brand-new "
                             "--username (must be unique across users); ignored for existing users.")

    subparsers = parser.add_subparsers(
        dest="command", required=True,
        # argparse builds each subcommand's own "usage: ..." line from this
        # prefix -- overriding it to include --username means e.g.
        # `main.py batch -h` shows "usage: main.py [--username USERNAME] batch
        # [-h] script", visually reminding you it goes BEFORE the subcommand
        # name (argparse requires this -- a subparser only recognizes its
        # own arguments, not the parent's, no matter where you put them).
        prog="main.py [--username USERNAME]",
    )
    addSubcommands(subparsers)

    p = subparsers.add_parser("batch", help="Run a sequence of subcommands from a file against one shared session",
                              description="Run a sequence of subcommands from a file (or stdin, via '-'). "
                              "Blank lines and lines starting with '#' are skipped. Stops at the "
                              "first error.")
    p.add_argument("script", help="Path to a script file, or '-' to read commands from stdin. "
                                   "E.g., python3 main.py --username demo-user batch commands.txt")
    p.set_defaults(func=_batch)

    return parser


def buildBatchLineParser() -> argparse.ArgumentParser:
    # Used only to parse each individual line of a batch script -- no
    # --username/--email here, since those are already fixed for
    # the whole batch run by the outer `main.py --username X batch ...` call.
    parser = argparse.ArgumentParser(prog="", add_help=True)
    subparsers = parser.add_subparsers(dest="command", required=True)
    addSubcommands(subparsers)
    return parser


def addSubcommands(subparsers) -> None:
    # ---- StorageManager (sM) ----
    p = subparsers.add_parser("display-all", help="Display the entire storage tree",
                              description="Display the entire storage tree. Operates only on this process's "
                                           "in-memory tree (never touches journal_db) -- does not use "
                                           "--username/--email. Use list-entries to see DB-persisted entries.")
    p.add_argument("--metric", choices=SORT_METRICS.keys(), default="filename", metavar=_METRIC_METAVAR)
    p.set_defaults(func=_display_all)

    p = subparsers.add_parser("display-folder", help="Display a single folder's contents",
                              description="Display a single folder's contents. Operates only on this process's "
                                           "in-memory tree -- does not use --username/--email.")
    p.add_argument("--folder", required=True)
    p.add_argument("--metric", choices=SORT_METRICS.keys(), default="filename", metavar=_METRIC_METAVAR)
    p.set_defaults(func=_display_folder)

    p = subparsers.add_parser("display-file", help="Display a single file's contents",
                              description="Display a single file's contents. Operates only on this process's "
                                           "in-memory tree -- does not use --username/--email.")
    _addFileRefArgs(p)
    p.set_defaults(func=_display_file)

    # ---- journal_db (persisted, encrypted entries; separate from sM's in-memory tree) ----
    p = subparsers.add_parser("list-entries", help="List journal entries persisted in journal_db for this user",
                              description="List journal entries persisted in journal_db for this user. "
                                           "Requires --username to match the username used when the entries were "
                                           "encrypted; does not use --email.")
    p.set_defaults(func=_list_entries)

    p = subparsers.add_parser("add-folder", help="Create a new folder",
                              description="Create a new folder. Operates only on this process's in-memory "
                                           "tree -- does not use --username/--email.")
    p.add_argument("--name", required=True)
    p.add_argument("--target", required=True, help="Name of the folder to create it inside")
    p.set_defaults(func=_add_folder)

    p = subparsers.add_parser("rename", help="Rename a folder or file",
                              description="Rename a folder or file. Operates only on this process's in-memory "
                                           "tree -- does not use --username/--email. Specify EITHER "
                                           "--folder (to rename a folder) OR one of the file-identification "
                                           "modes below (to rename a file) -- never both.")
    p.add_argument("--folder", help="Name or path of the folder to rename (omit if renaming a file instead)")
    _addFileRefArgs(p)
    p.add_argument("--new-name", required=True)
    p.set_defaults(func=_rename)

    p = subparsers.add_parser("move", help="Move a file to another folder",
                              description="Move a file to another folder. If the source is in Favorites or "
                                           "one of Continuity's Series/Volumes/Chapters/Pages entry folders, "
                                           "the original never actually leaves (Favorites is just a second "
                                           "reference to the same file; Continuity entries must stay in "
                                           "their chronological home) -- a duplicate is created and placed "
                                           "in --target instead. Operates only on this process's in-memory "
                                           "tree -- does not use --username/--email.")
    _addFileRefArgs(p)
    p.add_argument("--target", required=True)
    p.set_defaults(func=_move)

    p = subparsers.add_parser("delete", help="Delete a folder or file",
                              description="Delete a folder or file. Operates only on this process's in-memory "
                                           "tree -- does not use --username/--email. Specify EITHER "
                                           "--folder (to delete a folder) OR one of the file-identification "
                                           "modes below (to delete a file) -- never both.")
    p.add_argument("--folder", help="Name or path of the folder to delete (omit if deleting a file instead)")
    _addFileRefArgs(p)
    p.set_defaults(func=_delete)

    p = subparsers.add_parser("toggle-favorite", help="Toggle a file's favorite status",
                              description="Toggle a file's favorite status. Operates only on this process's "
                                           "in-memory tree -- does not use --username/--email.")
    _addFileRefArgs(p)
    p.set_defaults(func=_toggle_favorite)

    p = subparsers.add_parser("duplicate-file", help="Duplicate a file (lands in the same folder as the source)",
                              description="Duplicate a file. The duplicate always lands in the SAME folder as "
                                           "the source (auto-renamed to avoid a collision) -- there is no "
                                           "--target; use move afterward if you want it elsewhere. Operates "
                                           "only on this process's in-memory tree -- does not use "
                                           "--username/--email.")
    _addFileRefArgs(p)
    p.set_defaults(func=_duplicate_file)

    # ---- PageManager (pM) ----
    p = subparsers.add_parser("undo", help="Undo the last item action",
                              description="Undo the last item action. Operates only on this process's "
                                           "in-memory tree -- does not use --username/--email.")
    p.set_defaults(func=_undo)

    p = subparsers.add_parser("create-page", help="Create a new page (File)",
                              description="Create a new page (File). Operates only on this process's "
                                           "in-memory tree -- does not use --username/--email. "
                                           "No --target is needed -- --entry-type alone determines the "
                                           "containing folder (D -> Pages, W -> Chapters, M -> Volumes, "
                                           "Y -> Series). Content comes entirely from add-item afterward -- "
                                           "there is no way to set text content directly here.")
    p.add_argument("--name", required=True)
    p.add_argument("--entry-type", choices=ENTRY_TYPES.keys(), required=True, metavar=_ENTRY_TYPE_METAVAR)
    p.add_argument("--entry-num", type=int, required=True)
    p.set_defaults(func=_create_page)

    p = subparsers.add_parser("add-item", help="Add an item to a page",
                              description="Add an item to a page. Operates only on this process's in-memory "
                                           "tree -- does not use --username/--email.")
    _addFileRefArgs(p)
    p.add_argument("--content", required=True)
    p.set_defaults(func=_add_item)

    p = subparsers.add_parser("edit-item", help="Edit an item on a page",
                              description="Edit an item on a page. Operates only on this process's in-memory "
                                           "tree -- does not use --username/--email.")
    _addFileRefArgs(p)
    p.add_argument("--position", type=int, required=True)
    p.add_argument("--content", required=True)
    p.set_defaults(func=_edit_item)

    p = subparsers.add_parser("delete-item", help="Delete an item from a page",
                              description="Delete an item from a page. Operates only on this process's "
                                           "in-memory tree -- does not use --username/--email.")
    _addFileRefArgs(p)
    p.add_argument("--position", type=int, required=True)
    p.set_defaults(func=_delete_item)

    # ---- EncryptionManager (eM) ----
    p = subparsers.add_parser("encrypt", help="Encrypt a file and persist it to the journal DB",
                              description="Encrypt a file and persist it to journal_db. Requires --username "
                              "(scopes the journal_db/keyrecord_db rows) and --passphrase (prompted if omitted); "
                              "does not use --email. Refuses if this user's encrypt_choice is off "
                              "-- see set-encrypt-choice.")
    _addFileRefArgs(p)
    p.add_argument("--passphrase", help="Omit to be prompted securely")
    p.set_defaults(func=_encrypt)

    p = subparsers.add_parser("decrypt", help="Decrypt a previously-encrypted file",
                              description="Decrypt a previously-encrypted file. Requires --username (must match "
                              "the username used when it was encrypted) and --passphrase (prompted if omitted); "
                              "does not use --email. By default this is read-only (prints content "
                              "only) -- pass --unlock to also persist this ONE entry back to plaintext_data "
                              "(cyphertext cleared), making it editable via add-item/edit-item/delete-item "
                              "without affecting any other entry. (If this user's encrypt_choice is off -- see "
                              "set-encrypt-choice -- every decrypt behaves as if --unlock were passed.)")
    _addFileRefArgs(p)
    p.add_argument("--passphrase", help="Omit to be prompted securely")
    p.add_argument("--unlock", action="store_true",
                    help="Persist this one entry back to plaintext so it can be edited (add-item/edit-item/"
                         "delete-item), without affecting any other entry")
    p.set_defaults(func=_decrypt)

    p = subparsers.add_parser("set-encrypt-choice", help="Enable or disable encryption for this user",
                              description="Enable or disable encryption for this user (persisted to user_db, "
                              "so it's durable across invocations). Requires --username; does not use "
                              "--email. Turning it OFF when it was previously ON requires "
                              "--passphrase and bulk-reverts every currently-encrypted entry for this user "
                              "back to plaintext -- 'disabled' means nothing should remain encrypted in the "
                              "DB. Turning it back ON later does NOT automatically re-encrypt anything; "
                              "existing plaintext entries stay plaintext until `encrypt` is run on them again.")
    p.add_argument("--enabled", type=lambda s: s.lower() in ("true", "1", "yes", "on"), required=True,
                    metavar="true/false", help="true to enable encryption, false to disable it")
    p.add_argument("--passphrase", help="Only needed when disabling (to decrypt existing entries); omit to be prompted")
    p.set_defaults(func=_set_encrypt_choice)

    p = subparsers.add_parser("generate-encrypt-key", help="Generate a new encryption key",
                              description="Generate a new encryption key. Requires --username (scopes the "
                              "keyrecord_db row) and --passphrase (prompted if omitted); does not use "
                              "--email.")
    p.add_argument("--passphrase", help="Omit to be prompted securely")
    p.set_defaults(func=_generate_encrypt_key)

    p = subparsers.add_parser("know-reset-private-key", help="Case 1: change passphrase (you remember the old one)",
                              description="Case 1: change passphrase (you remember the old one). Requires "
                              "--username (scopes the keyrecord_db row), --old-passphrase (prompted if "
                              "omitted), and --email-code (run send-email-verification-code first); does not "
                              "use --email. A new passphrase is generated and printed once.")
    p.add_argument("--old-passphrase", help="Omit to be prompted securely")
    p.add_argument("--email-code", help="Omit to be prompted; run send-email-verification-code first")
    p.set_defaults(func=_know_reset_private_key)

    p = subparsers.add_parser("setup-security-questions", help="Configure security-question answers",
                              description="Configure security-question answers for --username's in-memory User "
                              "object (not persisted to any DB -- only lasts for this process); does not use "
                              "--email.")
    p.add_argument("--qa", nargs=2, metavar=("QUESTION", "ANSWER"), action="append", required=True,
                   help="Repeatable, e.g. --qa \"Pet's name?\" Fluffy")
    p.set_defaults(func=_setup_security_questions)

    p = subparsers.add_parser("generate-recovery-code", help="Generate a one-time recovery code",
                              description="Generate a one-time recovery code. Requires --username (scopes the "
                              "keyrecord_db row) and --passphrase (prompted if omitted); does not use "
                              "--email.")
    p.add_argument("--passphrase", help="Omit to be prompted securely")
    p.set_defaults(func=_generate_recovery_code)

    p = subparsers.add_parser("send-email-verification-code", help="Email a one-time verification code",
                              description="Emails a one-time verification code (valid for 10 minutes) to "
                              "--username's registered email via SMTP (see backend/.env.example). Required "
                              "before know-reset-private-key, recover-reset-private-key, or wipe-and-reprovision.")
    p.set_defaults(func=_send_email_verification_code)

    p = subparsers.add_parser("recover-reset-private-key", help="Case 2: reset passphrase using a recovery code",
                              description="Case 2: reset passphrase using a recovery code. Requires --username "
                              "(scopes the keyrecord_db row), --recovery-code, and --email-code (run "
                              "send-email-verification-code first); does not use --email. "
                              "A new passphrase is generated and printed once.")
    p.add_argument("--recovery-code", required=True)
    p.add_argument("--email-code", help="Omit to be prompted; run send-email-verification-code first")
    p.set_defaults(func=_recover_reset_private_key)

    p = subparsers.add_parser("wipe-and-reprovision", help="Case 3 (last resort): wipe old data, start fresh",
                              description="Case 3 (last resort): wipe old data, start fresh. Requires "
                              "--username (scopes the journal_db/keyrecord_db rows involved) and --email-code "
                              "(run send-email-verification-code first); does not use --email. A new passphrase "
                              "and recovery code are generated and printed once. Old journal entries/key records "
                              "are intentionally left in place -- no wipe is performed.")
    p.add_argument("--email-code", help="Omit to be prompted; run send-email-verification-code first")
    p.set_defaults(func=_wipe_and_reprovision)


def main():
    parser = buildParser()
    args = parser.parse_args()

    e = e2e(args.username, args.email)
    try:
        args.func(e, args)
    except ValueError as exc:
        # ValueError is used throughout e2e.py for expected, user-facing
        # failures (not found, duplicate name, etc.) -- print a clean
        # message instead of a raw traceback (batch mode already does this
        # per-line; this covers the same commands run directly, outside batch).
        print(f"Error: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
