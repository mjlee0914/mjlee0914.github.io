import time
import streamlit as st

# 무거운 작업 정의
# @st.cache_data -> 오렌지 추가 한번밖에 안됨.원본데이터 직렬화 한 뒤 
@st.cache_resource # 원문 그자체를 참조하므로 버튼 누를때마다 append된 orange 추가됨.
def load_cached_data():
    time.sleep(3) # 3초만큼의 시간이 걸림을 가정
    return ["apple", "banana", "grape"]

if st.button("load cached data"):
    fruits = load_cached_data()

    fruits.append("orange")

    st.json(fruits)

if st.button("empty cache"):
    load_cached_data.clear() # 캐시 비우기
