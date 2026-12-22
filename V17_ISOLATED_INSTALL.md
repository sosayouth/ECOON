# ECO:ON V0.17 — 전용 프로젝트 설치 준비
## 원칙
기존 프로젝트와 연결된 운영 화면에는 변경하지 않는다. 독립 프로젝트가 실제로 생성되고 정상 상태가 확인되기 전에는 아래 설치 절차를 실행하지 않는다. 공개 저장소에는 코드와 가상 검증자료만 포함한다. 이 문서는 실제 배포 완료 기록이 아니다.

## 설치 게이트
1. 새 프로젝트의 고유 ref·이름·조직·서울 리전·ACTIVE_HEALTHY를 제어판에서 확인하고 기존 운영 프로젝트 ref와 비교한다. 같거나 불명확하면 중단한다. 비용 발생 또는 기존 프로젝트 중지는 별도 승인 없이는 금지한다.
2. Supabase 보안 및 DB 상태, 초기 스키마, 신규 프로젝트의 기본 권한과 API 노출 설정을 확인한다. 14_v17_FRESH_PREFLIGHT_READ_ONLY.sql은 대상 확인 이후의 읽기 전용 보조 점검이다. 3개 집계가 모두 0일 때만 계속한다. 사전 점검은 실제 프로젝트 ref 확인을 대신하지 않는다.
3. 초기 설치 순서: 04_shared_project_LOCKED.sql → 07_v10_LOCKED.sql → 10_v13_WORKFLOW_LOCKED.sql → 12_v14_ASSET_JOURNAL_LOCKED.sql. 스키마 이름은 기존 명명 유지. 각 파일의 해시를 확인하고 단계별 기록을 작성한다. 오류 시 다음 파일 실행 금지. 이 단계는 모든 클라이언트 API 접근 차단, 19개 원본 테이블 RLS 활성, 비어 있는 자료 상태를 검증한다.
4. 실제 직원 계정은 신규 프로젝트의 Supabase Auth에서 별도 인증한다. 기존 로그인 토큰/패스워드 해시를 복제하지 않는다. 가상 시험 계정·시설만 우선 등록하며, 실제 데이터는 이관하지 않는다.
5. 별도 확인 후 08_v11_READ_ONLY.sql로 인증된 읽기 함수 2개만 부여. 전용 API 스키마만 노출 검토, 원본 ecoon 스키마는 노출하지 않는다. 실제 JWT, 비인증·비회원·다른 시설·만료·권한 회수 검증 및 보안 advisor 점검.
6. 월별 입력·태양광 일지의 쓰기 권한은 별도 정책 검토와 승인 후 신규 전용 환경에서만 단계적으로 검토한다. 11_v13_LAB_GRANTS_ONLY.sql 및 13_v14_LAB_GRANTS_ONLY.sql은 로컬 시험 전용이며 호스팅 서버에 직접 실행하지 않는다.
7. 쓰기 차단 복귀 방안: 08_v11_READ_ONLY.sql 권한 재적용 후보를 독립 시험 환경에서 검증. 원본 데이터와 승인 이력 삭제 금지. 백업·복구와 브라우저/실제 인쇄, 운영자 검토 통과 후 별도 운영 전환.

## 일괄 가상 설치 시험
`node cloud_lab/test_v17_isolated_install.mjs`
- 완전히 새로운 PGlite DB에 위 잠금 SQL 4단계 실행
- 19개 RLS 테이블, 두 클라이언트 역할의 테이블 직접 접근 0 및 함수 권한 0, 시설 자료 0
- 읽기 2개만 허용한 뒤 쓰기 차단 확인
- 가상 환경에서 월별·태양광 권한 9개 추가하여 동시 사용, 별도 검토자 승인, 조회자·관리자·다른 시설·비로그인 차단 확인
- 회원 비활성화 후 접근 거절, 읽기 전용 복귀 후 이력 보존 및 무관한 스키마 불변 확인
- Auth claims mock 사용. 실제 Supabase JWT·REST·운영 서버 복구 시험을 대체하지 않는다.

## 설치 SQL 해시 (SHA-256)
418764e7c497d466741a66f1386a83d8f7680996cf38f77ff1acd779d1534c9d  deploy/04_shared_project_LOCKED.sql
814f8a0cc1c1b63fd1bac8ca3d8deebe274da7be73767b07ab77ca0f2cb1a80f  deploy/07_v10_LOCKED.sql
c3a02cf84fd5383f21ea574a0961930cb1ae22e73fa1abdeee94fd05ee89b030  deploy/10_v13_WORKFLOW_LOCKED.sql
fdeb12b1e850113e28d7ef7868402d82e6fa0f7807664793b5a0f74138cbcb17  deploy/12_v14_ASSET_JOURNAL_LOCKED.sql
b85f03a451f58eae6327716b70d45f37e613c1f4aebbc8ad9dccfc89a9c99902  deploy/08_v11_READ_ONLY.sql
313cd290b78f93d694bc69c5bb322ec9b1c8bbc1d5b9c82d629eae3d3f7d859a  deploy/14_v17_FRESH_PREFLIGHT_READ_ONLY.sql
