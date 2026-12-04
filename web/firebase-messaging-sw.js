importScripts('https://www.gstatic.com/firebasejs/10.14.1/firebase-app-compat.js');
importScripts('https://www.gstatic.com/firebasejs/10.14.1/firebase-messaging-compat.js');
importScripts('/firebase-config.js');
firebase.initializeApp(self.SYNCHRONICITY_FIREBASE_CONFIG);
const messaging = firebase.messaging();
messaging.onBackgroundMessage((payload) => {
  const n = payload.notification || {};
  self.registration.showNotification(n.title || 'Synchronicity', {
    body: n.body || 'A family update is available.',
    icon: '/icons/Icon-192.png',
    data: payload.data || {},
  });
});
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const deepLink = event.notification.data && event.notification.data.deep_link;
  event.waitUntil(clients.matchAll({type: 'window', includeUncontrolled: true}).then((list) => {
    const client = list.find((item) => 'focus' in item);
    if (client) {
      client.postMessage({type: 'synchronicity-notification-click', deep_link: deepLink || ''});
      return client.focus();
    }
    return clients.openWindow('/');
  }));
});
