import json
import uuid
import streamlit as st
from flowise import Flowise, PredictionData

BASE_URL = st.secrets.get("FLOWISE_BASE_URL", "http://localhost:3000")
FLOW_ID = st.secrets.get("FLOWISE_FLOW_ID", "db6db3f5-d7e0-4aa6-ae61-1d034723485c")

SAMPLE_PROMPTS = [
    "ප්‍රාථමික යතුර (Primary Key) සහ ආගන්තුක යතුර (Foreign Key) අතර වෙනස උදාහරණයක් සහිතව පැහැදිලි කරන්න.",
    "පරිගණක ජාලයක භාවිතා වන ස්විචය (Switch) සහ රවුටරය (Router) අතර ප්‍රධාන වෙනස්කම් මොනවාද?",
    "NAND සහ NOR ද්වාර සර්වසම ද්වාර (Universal Gates) ලෙස හඳුන්වන්නේ ඇයි?",
    "ව්‍යුහාත්මක ක්‍රමලේඛනයේ (Structured Programming) මූලික ව්‍යුහ තුන කුමක්ද?",
    "Quantum Computing වල භාවිතා වන Qubit එකක් යනු කුමක්ද?",
]

st.set_page_config(
    page_title="ChathurXcel AI — G.C.E. O/L ICT",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Keep styling minimal so Streamlit's System / Light / Dark theme controls text & surfaces cleanly
st.markdown(
    """
    <style>
        .block-container {
            padding-top: 2rem;
        }
        [data-testid="stSidebar"] .stButton > button {
            text-align: left;
            white-space: normal;
            height: auto;
            padding: 0.5rem 0.7rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

client = Flowise(base_url=BASE_URL)

WELCOME_MESSAGE = (
    "ආයුබෝවන්! මම **ChathurXcel AI**. "
    "අ.පො.ස. (සා.පෙළ) ICT විෂය නිර්දේශයට අදාළ ඕනෑම ප්‍රශ්නයක් සිංහලෙන් අසන්න."
)

if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": WELCOME_MESSAGE,
            "sources": [],
        }
    ]

if "queued_prompt" not in st.session_state:
    st.session_state.queued_prompt = None


def reset_chat():
    st.session_state.session_id = str(uuid.uuid4())
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": WELCOME_MESSAGE,
            "sources": [],
        }
    ]
    st.session_state.queued_prompt = None


def normalize_sources(raw_sources) -> list[dict]:
    if not raw_sources:
        return []
    if isinstance(raw_sources, str):
        try:
            raw_sources = json.loads(raw_sources)
        except json.JSONDecodeError:
            return [{"index": 1, "title": "NIE ICT Source #1", "page": None, "content": raw_sources, "metadata": {}}]
    if not isinstance(raw_sources, list):
        return []

    cleaned = []
    for idx, item in enumerate(raw_sources, start=1):
        if isinstance(item, dict):
            meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
            title = (
                meta.get("source")
                or meta.get("file_name")
                or meta.get("filename")
                or item.get("source")
                or item.get("title")
                or f"NIE ICT Source #{idx}"
            )
            loc = meta.get("loc") if isinstance(meta.get("loc"), dict) else {}
            page = meta.get("page") or meta.get("page_number") or loc.get("pageNumber")
            snippet = (
                item.get("pageContent")
                or item.get("page_content")
                or item.get("content")
                or item.get("text")
                or ""
            )
            cleaned.append({
                "index": idx,
                "title": str(title),
                "page": page,
                "content": str(snippet).strip(),
                "metadata": meta,
            })
        else:
            cleaned.append({
                "index": idx,
                "title": f"NIE ICT Source #{idx}",
                "page": None,
                "content": str(item).strip(),
                "metadata": {},
            })
    return cleaned


def render_sources(sources: list[dict]):
    label = (
        f"📚 මූලාශ්‍ර (Textbook / Teacher Guide Sources) — {len(sources)} chunk(s)"
        if sources
        else "📚 මූලාශ්‍ර (Textbook / Teacher Guide Sources) — No retrieved chunks returned"
    )
    with st.expander(label, expanded=False):
        if not sources:
            st.caption("මෙම පිළිතුර සඳහා Flowise වෙතින් sourceDocuments ලැබී නොමැත (Out-of-syllabus හෝ direct reply).")
            return

        for src in sources:
            header = f"**{src['index']}. {src['title']}**"
            if src.get("page") is not None:
                header += f" — *Page {src['page']}*"
            st.markdown(header)
            if src.get("content"):
                st.caption(src["content"][:700] + ("..." if len(src["content"]) > 700 else ""))
            if src["index"] < len(sources):
                st.divider()


def stream_flowise_with_sources(question: str, collector: dict):
    completion = client.create_prediction(
        PredictionData(
            chatflowId=FLOW_ID,
            question=question,
            streaming=True,
            overrideConfig={"sessionId": st.session_state.session_id},
        )
    )
    for chunk in completion:
        parsed = json.loads(chunk) if isinstance(chunk, str) else chunk
        if not isinstance(parsed, dict):
            continue

        event = parsed.get("event")
        data = parsed.get("data")

        if event == "token" and data not in (None, ""):
            yield str(data)
        elif event == "sourceDocuments" and data:
            collector["sources"] = normalize_sources(data)
        elif isinstance(data, dict) and data.get("sourceDocuments"):
            collector["sources"] = normalize_sources(data["sourceDocuments"])


with st.sidebar:
    st.markdown("### 🎓 ChathurXcel ICT")
    st.caption("G.C.E. O/L Syllabus RAG Assistant")

    if st.button("✨ New Chat", key="new_chat_btn", use_container_width=True):
        reset_chat()
        st.rerun()

    st.divider()
    st.markdown("**Grade 10 & 11 Sample Prompts**")
    for i, sample in enumerate(SAMPLE_PROMPTS):
        preview = sample if len(sample) <= 68 else sample[:65] + "..."
        if st.button(preview, key=f"sample_prompt_{i}", use_container_width=True):
            st.session_state.queued_prompt = sample
            st.rerun()

    st.divider()
    st.caption(f"Session: `{st.session_state.session_id[:8]}`")

st.title("🎓 ChathurXcel AI")
st.caption("ශ්‍රී ලංකාවේ අ.පො.ස. (සා.පෙළ) තොරතුරු හා සන්නිවේදන තාක්ෂණය (ICT) ඉගෙනුම් සහායකය")

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            render_sources(msg.get("sources", []))

user_input = st.chat_input("ඔබේ ICT ප්‍රශ්නය මෙහි ටයිප් කරන්න...")
active_prompt = user_input or st.session_state.queued_prompt
if st.session_state.queued_prompt:
    st.session_state.queued_prompt = None

if active_prompt:
    st.session_state.messages.append({"role": "user", "content": active_prompt, "sources": []})
    with st.chat_message("user"):
        st.markdown(active_prompt)

    with st.chat_message("assistant"):
        collected = {"sources": []}
        full_response = st.write_stream(stream_flowise_with_sources(active_prompt, collected))
        render_sources(collected["sources"])

    st.session_state.messages.append({
        "role": "assistant",
        "content": full_response,
        "sources": collected["sources"],
    })