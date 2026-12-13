import os
from dotenv import load_dotenv

# Loads backend/.env (if present) so SMTP_* and other local-only secrets are
# available via os.environ without being committed to source control.
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

TEST_MODE = False