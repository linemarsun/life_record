/* 登录 / 首次创建管理员 */
import { api, showConnProblem } from "../api.js";
import { store, goto } from "../store.js";

export default {
  data() {
    return {
      needsSetup: false,
      username: "admin",
      password: "",
      password2: "",
      submitting: false,
    };
  },
  computed: {
    store() { return store; },
    serverAddr() { return window.location.host; },
  },
  async created() {
    try {
      const res = await api("/auth/status");
      this.needsSetup = res.needs_setup;
    } catch (e) {
      /* 网络异常时按登录模式展示 */
    }
  },
  methods: {
    async onSubmit() {
      if (this.needsSetup && this.password !== this.password2) {
        vant.showToast("两次输入的密码不一致");
        return;
      }
      this.submitting = true;
      try {
        const path = this.needsSetup ? "/auth/setup" : "/auth/login";
        const body = this.needsSetup
          ? { username: this.username || "admin", password: this.password }
          : { username: this.username, password: this.password };
        const res = await api(path, { method: "POST", body });
        store.user = res.user;
        const babyRes = await api("/baby");
        store.baby = babyRes.baby;
        goto("timeline");
      } catch (e) {
        if (e.status === 0) {
          showConnProblem(e, () => this.onSubmit());
        } else {
          vant.showFailToast(e.message || "操作失败");
        }
      } finally {
        this.submitting = false;
      }
    },
  },
  template: `
  <div class="login-page">
    <div class="login-hero">
      <div class="login-title">宝宝成长记</div>
      <div class="login-sub">记录她长大的每一天</div>
    </div>
    <van-form @submit="onSubmit">
      <van-cell-group inset>
        <van-field v-if="needsSetup" v-model="username" name="username" label="账号"
          placeholder="管理员账号，默认 admin" :rules="[{ required: true, message: '请输入账号' }]" />
        <van-field v-model="username" v-else name="username" label="账号"
          placeholder="账号" :rules="[{ required: true, message: '请输入账号' }]" />
        <van-field v-model="password" type="password" name="password" label="密码"
          :placeholder="needsSetup ? '设置密码（至少6位）' : '密码'"
          :rules="[{ required: true, message: '请输入密码' }, ...(needsSetup ? [{ validator: v => v.length >= 6, message: '密码至少6位' }] : [])]" />
        <van-field v-if="needsSetup" v-model="password2" type="password" name="password2" label="确认密码"
          placeholder="再输入一遍密码" :rules="[{ required: true, message: '请再次输入密码' }]" />
      </van-cell-group>
      <div style="margin: 26px 16px 10px;">
        <van-button round block type="primary" native-type="submit" :loading="submitting" loading-text="请稍候…">
          {{ needsSetup ? '创建管理员账号' : '登 录' }}
        </van-button>
      </div>
      <div style="text-align:center; color:#c8c9cc; font-size:12px;" v-if="needsSetup">
        首次使用，创建的密码请记牢，这是全家查看照片的钥匙
      </div>
    </van-form>
    <div class="login-footer">服务地址：{{ serverAddr }}　·　若与 start.bat 窗口显示的不一致，说明打开的不是本服务</div>
  </div>`,
};
