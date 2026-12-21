import time
import inspect
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Streamlit 실습 노트", layout="wide")
st.title("Streamlit 실습 노트")
st.caption("2026.12.21 · 직접 조작하면서 코드와 실행 흐름을 확인한다.")

def source(filename, title, explanation):
    st.markdown(f"**{filename} · {title}**")
    st.write(explanation)
    with st.expander(f"{filename} 전체 코드", expanded=True):
        st.code(Path(__file__).with_name(filename).read_text(), language="python")

st.header("1. 레이아웃")
st.write("with 블록은 위젯을 지정한 영역에 그리는 Python 컨텍스트 매니저다. "
         "블록을 나가면 원래 출력 위치로 돌아온다.")
st.sidebar.header("학습 메뉴")
st.sidebar.write("레이아웃 · 진행 상태 · 세션 · 캐시 · 부분 갱신 · 페이지")
left, right = st.columns(2)
with left:
    st.info("첫 번째 열")
with right:
    st.success("두 번째 열")
with st.container(border=True):
    st.write("컨테이너로 여러 요소를 묶는다.")
    placeholder = st.empty()
    if st.button("연결"):
        placeholder.success("connected!")
source("4_1.py", "레이아웃과 출력 위치", "sidebar는 메뉴 영역, columns는 열, container는 묶음, empty는 나중에 바꿀 출력 자리다. with 블록 안에 위젯을 작성하면 그 영역에 표시된다.")

tab1, tab2, tab3 = st.tabs(["menu1", "menu2", "menu3"])
with tab1:
    with st.expander("Question 1"):
        st.write("Answer for Question 1")
with tab2:
    st.write("두 번째 탭")
with tab3:
    st.write("세 번째 탭")
with st.popover("옵션"):
    st.checkbox("option 1")

@st.dialog("중요 공지")
def show_notice():
    st.write("12/25 is Christmas!")

if st.button("공지 열기"):
    show_notice()
st.caption("탭으로 화면을 구분하고, expander와 popover로 필요할 때 펼친다. dialog는 모달 창을 띄운다.")
source("4_2.py", "탭과 접기", "st.tabs로 여러 화면을 나누고 st.expander로 질문의 답을 펼치거나 접는다.")
source("4_3.py", "팝오버와 모달", "st.popover로 옵션을 열고 @st.dialog로 공지 창을 정의한다. 버튼을 누르면 공지 함수가 실행된다.")

st.markdown("**왜 `@st.dialog`를 붙였는가?**")
st.write("일반 함수는 호출하면 화면 본문에 요소를 그린다. @st.dialog가 붙으면 함수는 독립적인 모달 창으로 렌더링된다. 공지를 본문과 분리해 사용자가 필요할 때만 열도록 했다.")

st.header("2. 작업 진행 상태")
st.write("spinner는 작업 중임을 표시하고 progress는 수치로, status는 단계별 내용으로 진행 상황을 보여준다.")
if st.button("설치 실습 시작"):
    with st.spinner("처리 중..."):
        time.sleep(0.4)
    bar = st.progress(0)
    with st.status("설치 중...", expanded=True) as status:
        for step in range(1, 4):
            st.write(f"{step}단계 설치")
            time.sleep(0.4)
            bar.progress(step / 3)
        status.update(label="설치 완료", state="complete", expanded=False)
    st.toast("설치 완료")
if st.button("풍선"):
    st.balloons()
if st.button("눈"):
    st.snow()
source("4_4.py", "진행률과 알림", "spinner는 대기 상태, progress는 수치, status는 단계별 진행 내용을 표현한다. toast, balloons, snow로 완료를 알릴 수 있다.")

st.header("3. 세션 상태와 콜백")
st.write("위젯을 조작하면 스크립트가 다시 실행된다. session_state에 저장된 값은 같은 세션에서 유지된다.")
if "user_count" not in st.session_state:
    st.session_state.user_count = 0
if st.button("+1"):
    st.session_state.user_count += 1
st.metric("user_count", st.session_state.user_count)
if "theme_notice" not in st.session_state:
    st.session_state.theme_notice = "모드를 선택하세요."

def handle_theme_change(num):
    st.session_state.theme_notice = f"{st.session_state.theme} 선택 완료 (num={num})"

st.selectbox("화면 모드 선택", ["라이트 모드", "다크 모드", "시스템 기본값"],
             key="theme", on_change=handle_theme_change, kwargs={"num": 100})
st.info(st.session_state.theme_notice)
st.caption("선택값 저장 → on_change 콜백 실행 → 스크립트 재실행. kwargs는 콜백에 이름으로 전달할 인자다. 이 예시는 안내 문구를 갱신한다.")
st.markdown("**왜 `on_change`와 `kwargs`를 사용했는가?**")
st.write("on_change에는 함수 자체를 전달해야 값이 바뀌었을 때 실행된다. kwargs는 예약된 콜백 호출에 num=100을 넘긴다. 위젯 값 저장 후 콜백이 먼저 실행되므로 본문을 다시 그릴 때 최신 상태를 읽을 수 있다.")
source("5_1.py", "세션 상태와 콜백", "상태 키가 없을 때만 0으로 초기화하고 클릭할 때 1을 더한다. selectbox의 on_change는 최신 선택값을 읽어 안내 문구를 갱신한다.")

st.header("4. 캐시와 객체 참조")
st.write("같은 함수를 반복 호출할 때 cache_data는 직렬화된 결과의 복사본을, cache_resource는 같은 객체를 반환한다.")

@st.cache_data
def cached_data():
    time.sleep(0.3)
    return ["apple", "banana", "grape"]

@st.cache_resource
def cached_resource():
    time.sleep(0.3)
    return ["apple", "banana", "grape"]

col_data, col_resource = st.columns(2)
with col_data:
    st.subheader("cache_data")
    if st.button("복사본에 orange 추가"):
        fruits = cached_data()
        fruits.append("orange")
        st.session_state.data_result = fruits
    st.json(st.session_state.get("data_result", []))
with col_resource:
    st.subheader("cache_resource")
    if st.button("공유 객체에 orange 추가"):
        fruits = cached_resource()
        fruits.append("orange")
        st.session_state.resource_result = fruits.copy()
    st.json(st.session_state.get("resource_result", []))
if st.button("캐시 초기화"):
    cached_data.clear()
    cached_resource.clear()
    st.session_state.pop("data_result", None)
    st.session_state.pop("resource_result", None)
    st.rerun()
st.caption("두 버튼을 반복해서 눌러 비교한다. 공유 객체를 변경하면 다른 사용자에게도 영향을 줄 수 있다.")
st.markdown("#### 두 데코레이터의 실제 코드 비교")
with st.expander("cache_data 함수 코드", expanded=True):
    st.code(inspect.getsource(cached_data), language="python")
    st.write("왜 썼는가? 위젯을 조작할 때마다 I/O나 데이터 가공을 반복하지 않기 위해 반환값을 저장한다. 같은 인자로 다시 호출하면 직렬화된 결과의 복사본을 받으므로 append는 원본 캐시에 누적되지 않는다.")
with st.expander("cache_resource 함수 코드", expanded=True):
    st.code(inspect.getsource(cached_resource), language="python")
    st.write("왜 썼는가? 모델 및 DB 연결처럼 생성 비용이 큰 객체를 반복 생성하지 않고 재사용할 수 있다. 동일 객체를 참조하므로 리스트를 변경하면 다음 호출에도 반영된다. 사용자별 대화 기록에는 session_state를 사용한다.")
st.caption("데코레이터는 함수 정의 위에 붙여 호출 동작을 확장하는 Python 문법이다. 캐시 함수는 처음 호출할 때 계산하고 이후 동일한 입력에는 결과를 재사용한다.")
source("5_2.py", "캐시 객체와 직렬화", "cache_resource는 같은 리스트를 반환하고 append가 누적된다. cache_data로 바꾸면 매 호출마다 복사본에만 orange가 추가된다. clear로 초기화할 수 있다.")

st.header("5. 부분 재실행")
st.write("fragment 내부 위젯은 해당 함수만 다시 실행한다. 두 시각을 비교해 본다.")
st.write("전체 업데이트 시각", time.strftime("%H:%M:%S"))

@st.fragment
def show_live_data():
    st.write("부분 업데이트 시각", time.strftime("%H:%M:%S"))
    st.button("이 구역만 새로고침")

show_live_data()
st.markdown("**왜 `@st.fragment`를 붙였는가?**")
st.write("일반 위젯 이벤트는 전체 스크립트를 위에서 아래로 다시 실행한다. 실시간 데이터처럼 화면 일부만 자주 갱신되는 경우 fragment 함수 내부만 다시 실행해 불필요한 전체 계산을 줄일 수 있다. 함수 밖의 화면은 전체 재실행 전까지 갱신되지 않는다.")
source("5_3.py", "부분 재실행", "@st.fragment 내부 버튼을 누르면 함수 내부 시각만 바뀐다. 두 시각을 비교하면 전체 재실행과 부분 재실행의 차이를 확인할 수 있다.")

st.header("6. 페이지 이동")
st.write("st.Page는 화면 함수를 페이지로 등록하고 st.navigation은 선택한 페이지를 반환한다. pg.run()으로 그 페이지를 실행한다.")
st.caption("아래 코드는 별도 실행 파일의 실제 페이지 구성이다.")
source("6_2.py", "페이지 등록과 탐색", "st.Page로 두 화면 함수를 등록하고 st.navigation이 현재 선택한 페이지를 반환한다. pg.run()으로 그 페이지를 실행한다.")
