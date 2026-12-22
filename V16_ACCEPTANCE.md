# ECO:ON V0.16 — 운영 전 안정화
코드-only 브랜치에서 V0.15 통합 포털을 실 브라우저로 검증하도록 시험 코드를 추가한다. 실제 운영 docs/ 및 Supabase에 적용하지 않는다.

## 검증 및 실행
- python build_v15.py web/portal_v15.html : 공개용 가상 자료 파일 생성. 실자료 빌드 금지.
- npm test --prefix cloud_lab : 기존 업무/권한/통합 기능 회귀시험.
- python test_backup_v16.py : 가상 SQLite DB의 백업·신규 폴더 복원·해시·기존 대상 보호·손상 파일 차단 시험. Hosted Supabase 복구 검증과 다름.
- python -m pip install playwright==1.51.0 pypdf==5.4.0
- python -m playwright install --with-deps chromium
- python test_browser_v16.py : Chromium 1440px/390px 가상자료 화면, iframe CSP, 승인 시험의 홈 반영·분리, 태양광 가상 일지, A4 PDF 크기·금액, HTTP 요청 없음 검증. 테스트는 실패하면 배포 후보를 차단한다. 실물 인쇄·사람의 최종 시각 검토를 대체하지 않는다.

## 운영 분리
실제 사용자 데이터는 공개 repo, 브라우저 자동시험 또는 artifact로 전송하지 않는다. 실제 서버의 기존 승인된 읽기 전용 2개 함수만 유지한다. 전용 프로젝트 여부 확인 후 운영 서버·테스트 서버 분리 방안을 결정한다. 실제 Supabase 로그인/쓰기/사용자 동시접속/서버 백업·복구는 별도 검증 필요. 보안 권한 확장 전에 별도 승인한다.
