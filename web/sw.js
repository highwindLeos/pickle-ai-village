/* 피클 AI 마을 — 최소 서비스 워커 (PWA 홈 화면 설치 요건용)
 * 아무것도 캐시하지 않고 모든 요청을 네트워크로 그대로 보낸다.
 * (SSE / API / 정적 파일이 항상 최신 상태로 동작하도록 fetch 핸들러만 둔다) */
self.addEventListener('install', function () {
  self.skipWaiting();
});

self.addEventListener('activate', function (event) {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', function () {
  /* respondWith 를 호출하지 않으면 브라우저 기본 네트워크 요청이 그대로 진행된다 */
});
