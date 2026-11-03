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
    from unittest.mock import patch
    st.session_state["access_token"] = "token"
    st.session_state["user_role"] = "administrateur"
    st.session_state["current_user"] = {"email": "admin@ensai.fr"}

    with patch("streamlit.rerun") as mock_rerun:
        logout()
        assert "access_token" not in st.session_state
        assert "current_user" not in st.session_state
        mock_rerun.assert_called_once()


def test_check_authentication_unauthorized_stops():
    from unittest.mock import patch
    st.session_state.clear()

    with patch("streamlit.stop") as mock_stop:
        result = check_authentication()
        mock_stop.assert_called_once()
        assert result is False


def test_check_authentication_allowed_roles_success():
    st.session_state.clear()
    st.session_state["access_token"] = "token"
    st.session_state["user_role"] = "superviseur"

    assert check_authentication(allowed_roles=["superviseur", "administrateur"]) is True


def test_check_authentication_allowed_roles_forbidden():
    from unittest.mock import patch
    st.session_state.clear()
    st.session_state["access_token"] = "token"
    st.session_state["user_role"] = "utilisateur"

    with patch("streamlit.stop") as mock_stop:
        result = check_authentication(allowed_roles=["superviseur", "administrateur"])
        mock_stop.assert_called_once()
        assert result is False


def test_inject_custom_css():
    """Vérifier que la fonction inject_custom_css transmet bien les règles de style à Streamlit."""
    from utils.auth_guard import inject_custom_css
    from unittest.mock import patch

    with patch("streamlit.markdown") as mock_markdown:
        inject_custom_css()
        mock_markdown.assert_called_once()
        args, kwargs = mock_markdown.call_args
        assert "<style>" in args[0]
        assert kwargs.get("unsafe_allow_html") is True


def test_render_user_sidebar_authenticated():
    """Tester le rendu de la barre latérale pour un utilisateur connecté avec profil et badge."""
    from utils.auth_guard import render_user_sidebar
    from unittest.mock import patch, MagicMock

    st.session_state.clear()
    st.session_state["access_token"] = "jwt_token_123"
    st.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.fr",
        "role": "administrateur",
        "prenom": "Admin",
        "nom": "Système",
    }
    st.session_state["user_role"] = "administrateur"

    with patch("streamlit.sidebar") as mock_sidebar, \
         patch("streamlit.write") as mock_write, \
         patch("streamlit.caption") as mock_caption, \
         patch("streamlit.button", return_value=False):

        render_user_sidebar()
        # Vérification des affichages
        write_calls = [str(call.args[0]) for call in mock_write.call_args_list if call.args]
        assert any("Connecte en tant que" in c for c in write_calls)
        assert any("Admin Système" in c for c in write_calls)
        caption_calls = [str(call.args[0]) for call in mock_caption.call_args_list if call.args]
        assert any("Role : `Administrateur`" in c for c in caption_calls)


def test_render_user_sidebar_unauthenticated():
    """Tester le rendu de la barre latérale pour un visiteur non authentifié."""
    from utils.auth_guard import render_user_sidebar
    from unittest.mock import patch

    st.session_state.clear()

    with patch("streamlit.sidebar") as mock_sidebar, \
         patch("streamlit.caption") as mock_caption, \
         patch("streamlit.button", return_value=False):

        render_user_sidebar()
        caption_calls = [str(call.args[0]) for call in mock_caption.call_args_list if call.args]
        assert any("Visiteur non connecte" in c for c in caption_calls)
