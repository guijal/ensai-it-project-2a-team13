import streamlit as st

from utils.env_variables import display_values, load_environment_variables
from utils.log_init import initialize_logs

if "logs_initialized" not in st.session_state:
    initialize_logs("Streamlit App")
    load_environment_variables()
    display_values(include_prefix="BACKEND")
    st.session_state["logs_initialized"] = True

st.title("Application")

st.write(
    "Point d'entrée du frontend. "
    "Ajoutez vos écrans dans `src/pages/` : Streamlit les découvre automatiquement."
)
