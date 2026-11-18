"""Import real Chroma without opening the original checkout's private .env."""
from __future__ import annotations
import importlib
import os
from pathlib import Path


def load_rag_without_dotenv(root):
    root=Path(root).resolve();sandbox=root/'.runtime/w42/empty-config-import'
    sandbox.mkdir(parents=True,exist_ok=True)
    if (sandbox/'.env').exists():raise ValueError('the validation import sandbox must contain no .env')
    previous=Path.cwd()
    # Chroma creates default Settings objects while importing. No native client
    # or worker has started yet; restore the real CWD before any persistence.
    try:
        os.chdir(sandbox)
        chroma=importlib.import_module('chromadb')
        settings=importlib.import_module('chromadb.config').Settings
        settings.model_config={**settings.model_config,'env_file':None}
    finally:os.chdir(previous)
    module=importlib.import_module('src.rag.index')
    if module.Settings.model_config.get('env_file') is not None:raise ValueError('dotenv suppression did not apply')
    return module,{'dotenv_file_loading':False,'scope':'this validation process only; no source or configuration file edited',
                   'real_chromadb_module':str(Path(chroma.__file__).resolve()),'native_clients_started_during_bootstrap':0}
