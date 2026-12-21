import streamlit as st

st.sidebar.title("Menu")
st.sidebar.button("button")


col1, col2 = st.columns(2)

with col1: # 좌측 첫번째 영역. 여기서 with는 영역 블록을 나누어 줄 때 쓴다.
            # with 블록이 시작될 때 현재 그릴 위치 = col1로 설정. 실행이 끝나면 원래 위치로 되돌림.
    st.subheader("Col1")

with col2:
    st.subheader("Col2")

# 여러 위젯 요소를 묶어주는 상자. st.container
box = st.container(border=True)

with box:
    st.info("st.container() 영역")
    st.button("button 1")

# 지금은 비어있지만 추후에 결과물이 들어갈 자리 - st.empty()
# 특정 조건하에서 교체하는 방식으로 만들 수 있음
# 위치를 먼저 잡아주고 교체할 때 쓸 수 있는 방법
placeholder = st.empty()

if st.button("button 2"):
    placeholder.success("connected!")
