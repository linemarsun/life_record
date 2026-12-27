/* 全局状态与极简 hash 路由 */
const { reactive } = Vue;

const VIEWS = ["login", "timeline", "baby", "settings", "trash"];

const store = reactive({
  view: "timeline",
  user: null,
  baby: null,
});

function currentRoute() {
  const h = (location.hash || "").replace(/^#\/?/, "");
  return VIEWS.includes(h) ? h : "timeline";
}

function goto(view) {
  location.hash = "#/" + view;
}

window.addEventListener("hashchange", () => {
  store.view = currentRoute();
});
store.view = currentRoute();

export { store, goto };
