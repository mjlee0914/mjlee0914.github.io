import streamlit as st
import time

st.set_page_config(page_title="채팅 실습")
st.title("채팅과 스트리밍")
st.caption("세션 상태에 메시지를 저장하고 매번 말풍선을 다시 그린다. 사용자의 입력을 단어 단위로 출력하는 예시 챗봇이다.")

if "messages" not in st.session_state:
    st.session_state["messages"] = []

# {"role": "user | assistant", "content": "..."}
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])

# prompt = st.chat_input("ask chatbot")

if prompt := st.chat_input("ask chatbot"): # := 값 할당 + 조건식 체크 
    with st.chat_message("user"):
        st.write(prompt)

    st.session_state["messages"].append({"role": "user", "content": prompt})

    with st.chat_message("assistant"):
        def generate_response(): # llm 통해 답변이 왔음을 가정
            response = f"yeah, you said '{prompt}'."
            for word in response.split(" "):
                yield word + " "
                time.sleep(0.1)

        chatbot_response = st.write_stream(generate_response())
        st.session_state["messages"].append({"role": "assistant", "content": chatbot_response})

with st.sidebar:
    st.header("6_1.py · 채팅과 스트리밍")
    st.write("session_state에 메시지를 저장하고 반복문으로 대화 기록을 다시 그린다. chat_input은 새 입력을 받고 write_stream은 yield로 받은 조각을 차례로 출력한다.")
    with st.expander("6_1.py 핵심 코드", expanded=True):
        st.code('''if "messages" not in st.session_state:
    st.session_state["messages"] = []
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])

prompt = st.chat_input("ask chatbot")
# 이전 기록 + 새 메시지 저장 후 스트리밍
chatbot_response = st.write_stream(generate_response())
''', language="python")
