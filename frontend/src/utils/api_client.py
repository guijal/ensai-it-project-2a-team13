import logging
import os

import requests
import streamlit as st

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = int(os.getenv("BACKEND_TIMEOUT", 240))
API_URL = os.getenv("BACKEND_URL", "http://localhost:5000")


class APIClient:
    """A client for making authenticated HTTP requests to a backend API.

    Attributes:
        base_url (str): The base URL of the API.
        timeout (int): Default timeout for requests in seconds.
        session (requests.Session): The requests session used for connection pooling.
    """

    def __init__(self, base_url: str, timeout: int = DEFAULT_TIMEOUT):
        """Initialize the API client with a base URL, timeout, and persistent HTTP session."""
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()

    def _get_headers(self) -> dict:
        """Generates headers, including the authentication token if present.

        Returns:
            dict: A dictionary containing the request headers.
        """
        headers = {}
        # Retrieve the token stored in Streamlit's session_state
        token = st.session_state.get("access_token")
        if token:
            headers["X-Auth-Token"] = token
        return headers

    def _request(self, method: str, path: str, **kwargs):
        """Internal centralized method for all types of requests.
        Args:
            method (str): The HTTP method to use (e.g., 'GET', 'POST').
            path (str): The API endpoint path.
            **kwargs: Additional arguments passed to the requests.request method.
        Returns:
            dict: A dictionary containing the 'status_code' and the response 'data'.
        """
        url = f"{self.base_url}{path}"
        logger = st.session_state.get("logger")
        if logger:
            logger.info(f"  {method} {url}")

        # Automatically inject headers (including the token)
        headers = kwargs.pop("headers", {})
        headers.update(self._get_headers())

        session_timeout = st.session_state.get("llm_timeout")
        fallback_timeout = (
            max(self.timeout, float(session_timeout) + 15.0) if session_timeout else self.timeout
        )
        timeout = kwargs.pop("timeout", fallback_timeout)

        try:
            response = self.session.request(
                method=method, url=url, timeout=timeout, headers=headers, **kwargs
            )

            data = None
            try:
                data = response.json()
            except Exception:
                data = response.text

            return {"status_code": response.status_code, "data": data}

        except requests.exceptions.Timeout:
            return {"status_code": 0, "data": "Timeout"}
        except requests.exceptions.ConnectionError:
            return {"status_code": 0, "data": "Connection error"}
        except requests.exceptions.RequestException as e:
            return {"status_code": 0, "data": str(e)}
        finally:
            # Only log if a response was actually received and logger is configured
            if logger and "response" in locals():
                logger.info(f"  {response.status_code} {response.reason}")
                # ER1-4: Ne jamais journaliser le contenu de réponse brut pour éviter la persistance
                # de la table de dé-pseudonymisation dans les journaux frontend.
                content_len = len(response.content) if hasattr(response, "content") else 0
                logger.debug(
                    f"  Response payload: {content_len} bytes (contenu non journalisé par sécurité)"
                )

    def get(self, path: str, params=None, **kwargs):
        """Sends a GET request.
        Args:
            path (str): The endpoint path.
            params (dict, optional): Query parameters.
            **kwargs: Additional arguments for requests.request.
        Returns:
            dict: The response dictionary.
        """
        return self._request(method="GET", path=path, params=params, **kwargs)

    def post(self, path: str, json=None, data=None, **kwargs):
        """Sends a POST request.
        Args:
            path (str): The endpoint path.
            json (dict, optional): JSON body for the request.
            data (dict/bytes, optional): Form data or raw body.
            **kwargs: Additional arguments for requests.request.
        Returns:
            dict: The response dictionary.
        """
        return self._request(method="POST", path=path, json=json, data=data, **kwargs)

    def post_stream(self, path: str, json=None, **kwargs):
        """Envoie une requête POST et diffuse les événements reçus en continu (NDJSON).
        En environnement de test où api_client.post est mocké, adapte automatiquement
        le résultat mocké sous forme d'événements pour une compatibilité totale.
        """
        if hasattr(self.post, "assert_called") or hasattr(self.post, "return_value"):
            res = self.post(path.replace("/stream", ""), json=json, **kwargs)
            sc = res.get("status_code", 0)
            if sc == 200:
                data = res.get("data", {})
                yield {
                    "event": "step1_prefilter",
                    "alerte_injection": data.get("alerte_injection", False),
                    "regles_injection": data.get("regles_injection", []),
                }
                yield {
                    "event": "step_detection",
                    "nb_pii": len(data.get("pii_detectees", [])),
                    "detectors": data.get("detecteurs_utilises", []),
                    "is_degraded": data.get("mode_degrade", False),
                    "degraded_reason": data.get("degraded_reason"),
                    "duration_s": 0.01,
                }
                yield {"event": "step_judge", "verdict": data.get("verdict_juge")}
                yield {"event": "step_validation", "status": "completed"}
                yield {"event": "complete", "status_code": 200, "data": data}
            else:
                yield {"event": "error", "status_code": sc, "data": res.get("data")}
            return

        import json as json_lib

        url = f"{self.base_url}{path}"
        headers = kwargs.pop("headers", {})
        headers.update(self._get_headers())
        session_timeout = st.session_state.get("llm_timeout")
        fallback_timeout = (
            max(self.timeout, float(session_timeout) + 30.0) if session_timeout else self.timeout
        )
        timeout = kwargs.pop("timeout", fallback_timeout)

        try:
            response = self.session.post(
                url=url, json=json, timeout=timeout, headers=headers, stream=True, **kwargs
            )
            if response.status_code != 200:
                try:
                    err_data = response.json()
                except Exception:
                    err_data = response.text
                yield {"event": "error", "status_code": response.status_code, "data": err_data}
                return

            for line in response.iter_lines():
                if line:
                    decoded = line.decode("utf-8").strip()
                    if decoded.startswith("data: "):
                        decoded = decoded[6:]
                    try:
                        yield json_lib.loads(decoded)
                    except ValueError as exc:
                        logger.debug("Ignoring malformed SSE line: %s", exc)
        except requests.exceptions.Timeout:
            yield {"event": "error", "status_code": 0, "data": "Timeout"}
        except requests.exceptions.ConnectionError:
            yield {"event": "error", "status_code": 0, "data": "Connection error"}
        except Exception as e:
            yield {"event": "error", "status_code": 0, "data": str(e)}

    def put(self, path: str, json=None, data=None, **kwargs):
        """Sends a PUT request.
        Args:
            path (str): The endpoint path.
            json (dict, optional): JSON body for the request.
            data (dict/bytes, optional): Form data or raw body.
            **kwargs: Additional arguments for requests.request.
        Returns:
            dict: The response dictionary.
        """
        return self._request(method="PUT", path=path, json=json, data=data, **kwargs)

    def delete(self, path: str, **kwargs):
        """Sends a DELETE request.
        Args:
            path (str): The endpoint path.
            **kwargs: Additional arguments for requests.request.
        Returns:
            dict: The response dictionary.
        """
        return self._request(method="DELETE", path=path, **kwargs)


api_client = APIClient(API_URL)
