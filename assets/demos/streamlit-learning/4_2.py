import streamlit as st


tab1, tab2, tab3 = st.tabs(["menu1", "menu2", "menu3"])

with tab1:
    st.header("menu1")
    with st.expander("Question 1"):
        st.write("Answer for the Question 1")

with tab2:
    st.subheader("menu2")

with tab3:
    st.subheader("menu3")



