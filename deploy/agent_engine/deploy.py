"""Deploy to Agent Runtime. Needs FIRSTHAND_URL and FIRSTHAND_ACCESS_CODE in the environment."""
import os
import shutil
import subprocess
import sys

import vertexai
from vertexai import agent_engines

from firsthand_agent import root_agent

PROJECT = os.getenv("VERTEX_PROJECT", "autoreivs-app")
def credentials():
    """Application default credentials, else the signed-in gcloud CLI."""
    import google.auth
    from google.oauth2.credentials import Credentials

    try:
        return google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])[0]
    except google.auth.exceptions.DefaultCredentialsError:
        gcloud = shutil.which("gcloud.cmd") or shutil.which("gcloud")
        token = subprocess.check_output(
            [gcloud, "config", "config-helper", "--min-expiry=45m", "--format=value(credential.access_token)"],
            text=True, stdin=subprocess.DEVNULL).strip()
        return Credentials(token)


import google.auth

_creds = credentials()
google.auth.default = lambda *args, **kwargs: (_creds, PROJECT)  # the SDK's storage client ignores init(credentials=)
vertexai.init(project=PROJECT, location="us-central1", credentials=_creds, staging_bucket=f"gs://{PROJECT}-firsthandos")
settings = dict(
    agent_engine=agent_engines.AdkApp(agent=root_agent),
    requirements=["google-cloud-aiplatform[agent_engines,adk]", "cloudpickle", "pydantic", "requests"],
    extra_packages=["firsthand_agent"],
    env_vars={k: os.environ[k] for k in ("FIRSTHAND_URL", "FIRSTHAND_ACCESS_CODE")},
)
if len(sys.argv) > 1:
    remote = agent_engines.update(sys.argv[1], **settings)
else:
    remote = agent_engines.create(display_name="FirstHandOS operations", **settings)
print("RESOURCE", remote.resource_name)
