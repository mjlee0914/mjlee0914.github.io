---
title: "웹 API 권한 설계: RBAC와 ABAC"
date: 2026-12-03 00:00:00 +0900
tags: [Security, Authorization, RBAC, ABAC, Web API]
style: border
color: primary
description: "역할과 속성으로 게시글 API의 접근 권한을 설계하는 LFEL1004 학습 노트."
---

[English version]({{ '/blog/web-api-rbac-abac-en' | relative_url }})

로그인한 작성자가 자신의 글을 수정할 수 있다면, 다른 작성자의 글도 수정할 수 있을까? **인증(authentication)** 은 요청자가 누구인지 확인한다. **인가(authorization)** 는 그 요청자가 해당 글을 수정할 수 있는지 판단한다.

이 글은 Linux Foundation의 [Authentication & Authorization for Web/API (LFEL1004)](https://training.linuxfoundation.org/express-learning/web-api-authentication-and-authorization-lfel1004/) 공개 과정 소개를 출발점으로 삼았다. 게시글 API는 학습용 예제이며, ABAC는 RBAC와 함께 적용하는 방법을 살펴보기 위해 덧붙였다.

## RBAC는 역할에 권한을 묶는다

역할 기반 접근 제어(Role-Based Access Control)에서는 사용자에게 역할을 부여하고, 역할에 권한을 연결한다. 역할은 `author`처럼 사용자가 맡은 책임을 나타낸다. 권한은 `article:update`처럼 API가 허용하는 작업을 나타낸다.

| 역할 | 권한 |
| --- | --- |
| Reader | `article:read` |
| Author | `article:read`, `article:create`, `article:update` |
| Moderator | `article:read`, `article:delete` |

`PATCH /articles/{id}`는 `article:update` 권한을 요구한다. 서버가 특정 역할 이름 대신 작업에 필요한 권한을 확인하면, 나중에 다른 역할에 수정 권한을 부여해도 엔드포인트 코드를 바꿀 필요가 없다. 표에서는 운영자에게 삭제 권한만 추가했다. 수정 권한은 운영 업무에 필요해질 때 부여할 수 있다.

## ABAC는 요청에 관련된 속성을 평가한다

속성 기반 접근 제어(Attribute-Based Access Control)는 사용자, 리소스, 작업, 환경의 속성을 정책에 대입한다. 게시글의 작성자 ID, 사용자 ID, 게시 상태가 여기에 해당한다. 예를 들어 수정 요청에는 다음 조건을 모두 적용할 수 있다.

1. 역할을 통해 `article:update` 권한을 받았다.
2. 로그인한 사용자의 ID와 저장된 게시글의 작성자 ID가 같다.
3. 게시글이 초안 상태다.

두 작성자가 같은 역할이어도 같은 초안을 수정할 수 있는 사람은 한 명이다. 작성자가 자신의 초안을 발행하면 같은 사용자와 게시글에 대한 수정 결과도 달라진다. 이 예에서 RBAC는 수정 기능을 사용할 자격을 확인하고, 속성 기반 조건은 이 요청의 대상과 상태를 확인한다.

## 서버에서 확인하는 순서

서버는 먼저 자격 증명을 검증한다. 유효한 자격 증명이 없으면 일반적으로 `401 Unauthorized`를 반환한다. 인증한 뒤에는 신뢰할 수 있는 출처에서 권한과 게시글 정보를 가져와 정책을 평가한다. 위 조건을 충족하지 못한 수정 요청에는 이 예제에서 `403 Forbidden`을 반환한다.

역할을 JWT에 담으면 역할을 회수한 뒤에도 이미 발급된 토큰에 이전 역할이 남을 수 있다. 회수 즉시 반영해야 하는 작업이라면 요청 시점에 현재 권한을 서버에서 확인할 수 있다.

정책을 테스트할 때는 게시글 하나를 고정하고 호출자와 상태를 바꿔 보자. 작성자 본인의 초안 수정은 성공하고, 다른 작성자의 수정과 발행된 글 수정은 거절되어야 한다. 읽기 전용 사용자와 자격 증명이 없는 요청도 각각 확인하면 역할, 소유권, 상태, 인증 중 어떤 조건이 결과를 결정하는지 확인할 수 있다.
