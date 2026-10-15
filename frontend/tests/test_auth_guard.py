import streamlit as st

from utils.auth_guard import check_authentication, get_current_user, is_authenticated, logout


def test_is_authenticated_false():
    st.session_state.clear()
    assert is_authenticated() is False


def test_is_authenticated_true():
    st.session_state.clear()
    st.session_state["access_token"] = "valid_token"
    assert is_authenticated() is True


def test_get_current_user_default():
    st.session_state.clear()
    user = get_current_user()
    assert user["role"] == "visiteur"


def test_get_current_user_custom():
    st.session_state.clear()
    expected = {"email": "test@ensai.fr", "role": "superviseur"}
    st.session_state["current_user"] = expected
    assert get_current_user() == expected


def test_logout():
    st.session_state["access_token"] = "token"
    st.session_state["user_role"] = "administrateur"
    st.session_state["current_user"] = {"email": "admin@ensai.fr"}

    # Mock st.rerun to prevent Streamlit control-flow exception
    rerun_called = []
    st.rerun = lambda: rerun_called.append(True)

    logout()
    assert "access_token" not in st.session_state
    assert "current_user" not in st.session_state
    assert len(rerun_called) == 1


def test_check_authentication_unauthorized_stops():
    st.session_state.clear()
    stopped = []
    st.stop = lambda: stopped.append(True)

    result = check_authentication()
    assert len(stopped) == 1
    assert result is False


def test_check_authentication_allowed_roles_success():
    st.session_state.clear()
    st.session_state["access_token"] = "token"
    st.session_state["user_role"] = "superviseur"

    assert check_authentication(allowed_roles=["superviseur", "administrateur"]) is True


def test_check_authentication_allowed_roles_forbidden():
    st.session_state.clear()
    st.session_state["access_token"] = "token"
    st.session_state["user_role"] = "utilisateur"

    stopped = []
    st.stop = lambda: stopped.append(True)

    result = check_authentication(allowed_roles=["superviseur", "administrateur"])
    assert len(stopped) == 1
    assert result is False
