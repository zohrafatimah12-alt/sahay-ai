import plotly.graph_objects as go
import streamlit as st

from components.ui import header
from modules.homeguard.safety_report import to_markdown
from services import database as db
from services.report_service import load_reports

header("Reports", "Your saved home-safety assessments.")
reports = load_reports()
if not reports:
    st.info("No saved reports yet.")
    st.page_link("views/homeguard.py", label="Assess a room in HomeGuard →")
    st.stop()
chrono = reports[::-1]
fig = go.Figure()
for name, key, color in (("Potential hazards", "hazards", "#B8481F"), ("Uncertain", "uncertain", "#8A6A55")):
    fig.add_bar(name=name, x=[f"#{r['id']}" for r in chrono], y=[len(r["data"][key]) for r in chrono], marker_color=color)
fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#3B2416", barmode="group",
                  xaxis_title="Report", yaxis_title="Detections", height=320, margin=dict(l=10, r=10, t=10, b=10))
st.plotly_chart(fig, theme=None)
for r in reports:
    with st.expander(f"#{r['id']} {r['title']} · {r['created']}"):
        text = to_markdown(r["data"], r["title"])
        st.text(text)
        a, b = st.columns(2)
        a.download_button("Download", text, f"report-{r['id']}.md", key=f"d{r['id']}")
        b.button("Delete report", key=f"x{r['id']}", on_click=db.delete, args=("reports", r["id"]))
