"""Authenticate before opening storage; demo sessions have independent identities."""
import os
import streamlit as st
from streamlit.errors import StreamlitAPIException
from opportunity_hunter.infrastructure.accounts import AccountIdentity

def require_identity() -> AccountIdentity:
    mode = os.environ.get("OPPORTUNITY_HUNTER_AUTH_MODE", "oidc")
    if mode == "demo":
        identity = st.session_state.get("_demo_identity")
        if not isinstance(identity, AccountIdentity):
            identity = AccountIdentity.demo()
            st.session_state["_demo_identity"] = identity
        return identity
    if mode != "oidc":
        st.error("OPPORTUNITY_HUNTER_AUTH_MODE must be oidc or demo.")
        st.stop()
    if st.user.get("is_logged_in", False):
        try:
            return AccountIdentity.from_claims(st.user.to_dict())
        except ValueError:
            clear_workspace_state()
            st.warning("Your sign-in has expired. Sign out and sign in again.")
            if st.button("Sign out", key="expired_logout"):
                st.logout()
            st.stop()
    clear_workspace_state()
    st.title("Sign in to Opportunity Hunter", anchor=False)
    st.caption("Your profile, documents, imports and application history belong to your account.")
    try:
        configured = bool(st.secrets["auth"].get("client_id"))
    except (FileNotFoundError, KeyError, StreamlitAPIException):
        configured = False
    if not configured:
        st.info("Sign-in needs an OIDC provider configured in .streamlit/secrets.toml. See setup.md. "
                "For a synthetic local demo, set OPPORTUNITY_HUNTER_AUTH_MODE=demo.")
    elif st.button("Sign in", key="account_login", type="primary"):
        try:
            st.login()
        except StreamlitAPIException:
            st.error("Sign-in is unavailable. Check the server's OIDC configuration.")
    st.stop()
    raise RuntimeError("Sign-in is required.")

def clear_workspace_state() -> None:
    for key in list(st.session_state):
        del st.session_state[key]

def bind_identity(identity: AccountIdentity) -> None:
    if st.session_state.get("_workspace_owner") != identity.key:
        clear_workspace_state()
        st.session_state["_workspace_owner"] = identity.key
        if identity.is_demo:
            st.session_state["_demo_identity"] = identity

def render_account(identity: AccountIdentity) -> None:
    if identity.is_demo:
        st.badge("Isolated synthetic demo", color="orange")
        st.caption("This demo belongs to this browser session. Use synthetic data only.")
    else:
        st.badge("Private workspace", color="green")
        st.text(identity.display_name)
        if st.button("Sign out", key="account_logout"):
            clear_workspace_state()
            st.logout()
