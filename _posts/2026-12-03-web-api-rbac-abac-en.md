---
title: "Web API Authorization with RBAC and ABAC"
date: 2026-12-03 00:00:00 +0900
tags: [Security, Authorization, RBAC, ABAC, Web API]
style: border
color: primary
description: "An LFEL1004 study note on combining roles and attributes in a blog API."
---

[한국어 버전]({{ '/blog/web-api-rbac-abac-ko' | relative_url }})

If an author can edit their own article after signing in, can they edit another author’s article too? **Authentication** establishes who is making the request. **Authorization** decides whether that caller may edit the specific article.

This study note starts from the Linux Foundation’s public course overview for [Authentication & Authorization for Web/API (LFEL1004)](https://training.linuxfoundation.org/express-learning/web-api-authentication-and-authorization-lfel1004/). The blog API is an original example, and ABAC is included to show how attribute-based rules can complement RBAC.

## RBAC groups permissions into roles

Role-Based Access Control assigns roles to users and permissions to roles. A role such as `author` represents a responsibility. A permission such as `article:update` represents an operation the API allows.

| Role | Permissions |
| --- | --- |
| Reader | `article:read` |
| Author | `article:read`, `article:create`, `article:update` |
| Moderator | `article:read`, `article:delete` |

`PATCH /articles/{id}` requires `article:update`. When the endpoint checks for that permission, you can grant it to another role later without changing the endpoint. The moderator in this example gets deletion privileges and can receive editing privileges if the job requires them.

## ABAC evaluates attributes of the request

Attribute-Based Access Control evaluates properties of the caller, resource, action, or environment. The caller’s ID, the article’s author ID, and the article’s status are all attributes. An edit policy can require all three of these conditions.

1. The caller has `article:update` through an assigned role.
2. The caller’s verified ID matches the author ID stored on the article.
3. The article is a draft.

Two people can share the Author role while only one can edit a given draft. Publishing that draft also changes the decision for its author. In this example, RBAC grants access to the editing operation, and the attribute-based conditions decide whether the operation is permitted on this article in its current state.

## Enforcing the policy on the server

The server first verifies the caller’s credentials. Missing or invalid credentials typically result in `401 Unauthorized`. After authentication, the server loads permissions and article data from trusted sources and evaluates the policy. In this example, an authenticated edit request that fails the policy receives `403 Forbidden`.

A JWT that carries role claims can keep an earlier role assignment until the token expires or the application invalidates it. If a sensitive operation requires revocation to take effect immediately, the server can check the caller’s current permissions on each request.

To test the policy, keep the article fixed and vary the caller and article state. Its author should be able to edit the draft. Another author should be denied, as should the owner after publication. Test a read-only caller and a request without credentials as well so each condition gets exercised independently.
