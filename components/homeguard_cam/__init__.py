from pathlib import Path

import streamlit.components.v1 as components

bridge = components.declare_component("homeguard_bridge", path=str(Path(__file__).parent))
