/* 应用入口：注册组件、启动时恢复登录态与宝宝档案 */
import { api } from "./api.js";
import { store, goto } from "./store.js";
import LoginView from "./views/login.js";
import TimelineView from "./views/timeline.js";
import BabyView from "./views/baby.js";
import SettingsView from "./views/settings.js";
import TrashView from "./views/trash.js";

const App = {
  computed: {
    viewComp() {
      return {
        login: "view-login",
        timeline: "view-timeline",
        baby: "view-baby",
        settings: "view-settings",
        trash: "view-trash",
      }[store.view];
    },
  },
  template: `<component :is="viewComp" />`,
};

const app = Vue.createApp(App);
app.config.errorHandler = (err, _vm, info) => {
  (window.__appErrs = window.__appErrs || []).push(`${info}: ${err && err.stack || err}`);
  console.error("[lr]", info, err);
};
app.use(vant);
app.component("view-login", LoginView);
app.component("view-timeline", TimelineView);
app.component("view-baby", BabyView);
app.component("view-settings", SettingsView);
app.component("view-trash", TrashView);

// 底部标签栏（时光 / 宝宝 / 设置）
app.component("tab-bar", {
  props: { active: { type: String, default: "timeline" } },
  computed: {
    current: {
      get() { return this.active; },
      set(v) { if (v && v !== this.active) goto(v); },
    },
  },
  template: `
  <van-tabbar v-model="current">
    <van-tabbar-item name="timeline" icon="photo-o">时光</van-tabbar-item>
    <van-tabbar-item name="baby" icon="smile-o">宝宝</van-tabbar-item>
    <van-tabbar-item name="settings" icon="setting-o">设置</van-tabbar-item>
  </van-tabbar>`,
});

app.mount("#app");

// 恢复登录态（401 时 api 会自动跳到登录页）
(async () => {
  try {
    const me = await api("/auth/me");
    store.user = me.user;
    const res = await api("/baby");
    store.baby = res.baby;
    // 会话有效但还停在登录页（如上次直接刷新），引导进时光页
    if (store.view === "login") goto("timeline");
  } catch (e) { /* 未登录 */ }
})();
