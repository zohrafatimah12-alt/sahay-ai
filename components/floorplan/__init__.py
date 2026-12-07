from pathlib import Path

import streamlit.components.v1 as components

floorplan = components.declare_component("sahay_floorplan", path=str(Path(__file__).parent))
