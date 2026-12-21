# ECO:ON V0.7 — 운영 전환 검증 절차
## 1. 현재 상태
- 로컬 SQLite + loopback HTTP 전용. GitHub 원격 저장소/Supabase 신규 프로젝트는 미생성. 기존 프로젝트에 변경 없음.
- 공개 배포·GitHub Pages·공유 PC/외부 LAN 접속 금지. 현재 서버는 TLS나 네트워크 서버가 아님.
- 별도 비공개 GitHub 저장소를 만든 뒤 코드만 푸시. 실제 데이터, 분석 스냅샷, 백업, 환경변수, DB 및 비밀번호 해시는 절대로 커밋하지 않음.
- 이전 프로젝트 또는 기존 계정 스키마에 연결하지 않음. Supabase 생성 전 조직·요금 확인(유료 발생 시 별도 승인).

## 2. 새 Supabase 검증 환경 (미실행)
1. 소사청 계정의 대상 조직을 확인하고 독립 ECOON 테스트 프로젝트를 생성한다. 기존 프로젝트 ID와 혼동 방지.
2. 연결 후 현재 스키마·데이터·보안 상태를 확인하고, 백업 및 롤백 계획 수립. 새 프로젝트 외 실행 금지.
3. db/postgres_draft.sql의 01단계는 전체 client grant 차단과 RLS 활성화. 실제 운영행에 대한 쓰기 API 없음.
4. 별도 검증에서 사용자 2명과 시설 2개를 등록한 뒤 02_read_rpc_REVIEW_ONLY.sql을 검토한다. 사용자별 membership 검증, 고정 search_path, 스키마 외부 쓰기 금지. ecoon 자체는 API 노출하지 않음. 테스트 후에만 ecoon_api 노출 검토.
5. 반드시 테스트: 미인증 호출, 다른 시설 조회, 비활성 회원, 없는 년도, 서비스 키 없는 호출, 미승인 자료 비노출, 승인 최신본만 조회, 빈 결과, 함수 권한·스키마 grant 점검. 클라이언트로 서비스 키/DB 연결 문자열 제공 금지.
6. 쓰기는 서버 인증된 주체·권한을 이용한 트랜잭션 RPC로 별도 구현 및 시험: 자기 승인, 다른 시설, 수정 경쟁, 반려 사유, 최신 버전, append-only 침해, 원자성, 변경 로그. 현재 PostgreSQL 엔진 미실행 상태이며 02단계도 초안.
7. Auth MFA/비밀번호 재설정, HTTPS, 세션 만료/보안로그, 실제 계정·개인정보 검토, 데이터 백업 복구 실습, 장애 시 롤백, 모바일/인쇄 QA 완료 후에만 사용 승인.
8. 원본 자료는 검증용 역사 승인 상태임을 명시. 기관 검토 후 공식 승인 이관. 엑셀 원본/가스 단위/2026 누락분 및 KMA 교차검증.
9. Supabase와 프런트엔드 연결은 미완료. 로컬 계정 해시를 Supabase에 임의 업로드하지 않으며 별도로 업무 계정을 발급.

## 참고
- Supabase RLS: https://supabase.com/docs/guides/database/postgres/row-level-security
- Supabase keys: https://supabase.com/docs/guides/getting-started/api-keys
- OWASP password storage: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
- OWASP session: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
