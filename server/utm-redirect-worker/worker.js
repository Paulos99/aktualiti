// Edge-редиректор с сохранением query string (?utm_...) для www.aktuality.ru и /blog без завершающего слэша
export default {
  async fetch(request) {
    const url = new URL(request.url);
    // 1. www.aktuality.ru -> https://aktuality.ru (301 с сохранением path и query)
    if (url.hostname === "www.aktuality.ru") {
      url.hostname = "aktuality.ru";
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }
    // 2. /blog и /blog/<slug> без завершающего слэша -> + "/" с сохранением query (?utm_...)
    if (url.hostname === "aktuality.ru" && /^\/blog(\/[a-z0-9-]+)?$/i.test(url.pathname)) {
      url.pathname += "/";
      return Response.redirect(url.toString(), 301);
    }
    return fetch(request);
  },
};
