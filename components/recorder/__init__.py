from pathlib import Path

import streamlit.components.v1 as components

recorder = components.declare_component("sign_recorder", path=str(Path(__file__).parent))
