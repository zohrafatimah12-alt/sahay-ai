import streamlit as st

from components import art, dashboard


st.html(f'''<div class="brand">SAHAY<span> AI</span></div><div class="hero"><div>
<h1>Technology that makes <em>everyday life</em> more accessible.</h1>
<p>An intelligent assistive platform connecting communication support, home accessibility and caregiver assistance.</p></div>
<div><img src="{art.wave()}" alt="Abstract blue particle wave"></div></div>''')
a, b, _ = st.columns([1.3, 1.3, 3])
a.html('<a class="cta solid" href="#features" target="_self">Explore SAHAY AI</a>')
with b.container(key="cta_dash"):
    st.page_link("views/dashboard.py", label="View Dashboard")

st.html("""<div class="grid two">
<div class="card"><h4>The problem</h4><p>Many Deaf and hard-of-hearing people are not understood at home or at services, miss sound-based alerts,
and homes often hold obstacles that make moving around harder.</p></div>
<div class="card"><h4>Our prototype</h4><p>One free, simple web app that demonstrates four kinds of help: a few Indian Sign Language signs to text,
a photo check for obstacles, visual alerts, and a way to ask a caregiver for help.</p></div></div>""")

st.subheader("Try the demonstration")
st.write("No camera needed: SignConnect has sample sign clips, and the alerts and caregiver screens are simulations.")
for column, (page, label, note) in zip(st.columns(4), (
        ("views/signconnect.py", "SignConnect", "Nine isolated ISL greetings"),
        ("views/homeguard.py", "HomeGuard", "Check a room photo"),
        ("views/alerts.py", "Accessible Alerts", "Simulated visual alerts"),
        ("views/caregiver.py", "Caregiver Connect", "Simulated help requests"))):
    with column.container(key=f"cta_card_{label.replace(' ', '_')}", border=True):
        st.page_link(page, label=label)
        st.caption(note)

st.html(dashboard.preview())
st.caption("This preview is drawn from your stored records, using the same components as the dashboard.")

FEATURES = [
    ("SignConnect", "Communication <em>without barriers.</em>", "Recognize selected Indian Sign Language gestures and convert them into readable text and speech.", art.hand(), "views/signconnect.py"),
    ("HomeGuard", "Make your home <em>more accessible.</em>", "Analyse household images to identify supported potential obstacles and accessibility concerns.", art.room(scan=False), "views/homeguard.py"),
    ("Accessible Alerts", "Important alerts, <em>made visible.</em>", "Clear visual notifications designed for users who may not hear conventional alerts.", art.notice(), "views/alerts.py"),
    ("Caregiver Connect", "Support <em>when it matters.</em>", "Share assistance requests and home-safety reports with caregivers, with user-controlled consent.", art.care(), "views/caregiver.py"),
]
st.html('<div id="features"></div>')
for i, (name, title, text, image, page) in enumerate(FEATURES):
    st.html(f'<div class="feature {"flip" if i % 2 else ""}"><div><span class="pill">{name}</span><h2>{title}</h2><p>{text}</p></div>'
            f'<figure><img src="{image}" alt="{name} interface illustration"><figcaption>Illustration of the interface, not a real analysis</figcaption></figure></div>')
    with st.container(key=f"cta_{i}"):
        st.page_link(page, label=f"Open {name} →")
def section(title, items):
    return f'<div class="card"><h4>{title}</h4><ul>{"".join(f"<li>{x}</li>" for x in items)}</ul></div>'


st.html('<div class="grid two">' + section("How it works", [
    "Sign: your browser records 3.5 seconds, or you give a video. Hand landmarks are found and a small classifier compares the movement with nine signs. Unsure results are shown as Unknown.",
    "Home: a general object detector finds common items in one photo; you mark the walking path and doorway.",
    "Alerts and caregiver: events are simulated and shown on screen."])
    + section("Intended beneficiaries", ["Deaf and hard-of-hearing people", "Older people and people with limited mobility",
                                         "Family members and caregivers", "Community organisations exploring accessibility"])
    + section("Current limitations", [
        "Only nine isolated greetings; no sentences and no full ISL translation.",
        "Trained on a small public dataset; not validated with Deaf signers. Webcam accuracy has not been measured.",
        "The home check can miss hazards and is not a safety certificate.",
        "Nothing is sent to anyone; no emergency service is contacted."])
    + section("Roadmap", ["Co-design and testing with Deaf signers and ISL experts", "Recordings from more signers, tested on people not in training",
                          "Face and body cues, more signs", "Real, consented notifications and sound detection"])
    + '</div>')
st.caption("Sign data: INCLUDE (AI4Bharat), CC BY 4.0.")
st.caption("SAHAY AI is an assistive prototype. It is not a medical device, a full sign-language translator or an emergency service.")
