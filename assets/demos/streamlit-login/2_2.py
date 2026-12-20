import streamlit as st

from ascii_theme import apply_ascii_theme

apply_ascii_theme()  # 🌬️ 바람에 흔들리는 ASCII 아트 테마 (ascii_theme.py)

st.header("Sign In")
st.divider()

with st.form("sign_up_form"):
    email = st.text_input("email",type='email', key='email')
    password = st.text_input("password", type='password', key='password')

    signin_btn = st.form_submit_button("Login", width="stretch")  # 버튼을 폼 너비만큼 꽉 채우기

if signin_btn:
    st.success(f'Hi, {email.split('@')[0]}!')
