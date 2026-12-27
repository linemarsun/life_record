/* 设置：修改密码、退出登录（宝宝信息已拆分到「宝宝」页） */
import { api, showConnProblem } from "../api.js";
import { store, goto } from "../store.js";

export default {
  data() {
    return {
      pw: { old_password: "", new_password: "", password2: "" },
      savingPw: false,
      importShow: false,
      importPath: "",
      importing: false,
    };
  },
  computed: {
    store() { return store; },
  },
  methods: {
    goTrash() {
      goto("trash");
    },
    async startImport() {
      if (!this.importPath.trim()) {
        vant.showToast("请先填写文件夹路径");
        return;
      }
      this.importing = true;
      const toast = vant.showLoadingToast({ message: "正在扫描导入…", forbidClick: true, duration: 0 });
      try {
        const res = await api("/media/import-folder", {
          method: "POST",
          body: { path: this.importPath.trim() },
          timeout: 600000,
        });
        vant.closeToast();
        this.importShow = false;
        vant.showConfirmDialog({
          title: "导入完成",
          message: `共扫描 ${res.total} 个文件\n新增 ${res.added}，重复跳过 ${res.duplicates}，失败 ${res.failed.length}${res.pairs ? `，配对实况 ${res.pairs} 组` : ""}`,
          showCancelButton: false,
          confirmButtonText: "好的",
        }).catch(() => {});
      } catch (e) {
        vant.closeToast();
        if (e.status === 0) {
          showConnProblem(e, () => this.startImport());
        } else if (e.status !== 401) {
          vant.showFailToast(e.message || "导入失败");
        }
      } finally {
        this.importing = false;
      }
    },
    async changePw() {
      if (!this.pw.old_password || !this.pw.new_password) {
        vant.showToast("请填写原密码和新密码");
        return;
      }
      if (this.pw.new_password.length < 6) {
        vant.showToast("新密码至少6位");
        return;
      }
      if (this.pw.new_password !== this.pw.password2) {
        vant.showToast("两次输入的新密码不一致");
        return;
      }
      this.savingPw = true;
      try {
        await api("/auth/change-password", { method: "POST", body: this.pw });
        this.pw = { old_password: "", new_password: "", password2: "" };
        vant.showToast({ type: "success", message: "密码已修改，其他设备需重新登录" });
      } catch (e) {
        if (e.status === 0) {
          showConnProblem(e, () => this.changePw());
        } else if (e.status !== 401) {
          vant.showFailToast(e.message || "修改失败");
        }
      } finally {
        this.savingPw = false;
      }
    },
    async logout() {
      try {
        await vant.showConfirmDialog({ title: "退出登录", message: "确定要退出吗？" });
      } catch (e) {
        return; // 用户取消
      }
      try {
        await api("/auth/logout", { method: "POST" });
      } catch (e) { /* ignore */ }
      store.user = null;
      goto("login");
    },
  },
  template: `
  <div class="page">
    <van-nav-bar title="设置" />

    <div class="settings-section-title">账号安全</div>
    <van-cell-group inset>
      <van-field v-model="pw.old_password" type="password" label="原密码" />
      <van-field v-model="pw.new_password" type="password" label="新密码" placeholder="至少6位" />
      <van-field v-model="pw.password2" type="password" label="确认新密码" />
    </van-cell-group>
    <div style="margin: 16px;">
      <van-button block round :loading="savingPw" @click="changePw">修改密码</van-button>
    </div>

    <div class="settings-section-title">数据管理</div>
    <van-cell-group inset>
      <van-cell title="回收站" is-link value="已删除内容可恢复" @click="goTrash" />
      <van-cell title="批量导入电脑文件夹" is-link @click="importShow = true" />
    </van-cell-group>

    <div class="settings-section-title">关于</div>
    <van-cell-group inset>
      <van-cell title="版本" value="M1 · 核心相册" />
      <van-cell title="数据位置" value="本机 D:\\life_record_data" />
    </van-cell-group>

    <div style="margin: 24px 16px;">
      <van-button block round type="danger" plain @click="logout">退出登录</van-button>
    </div>

    <tab-bar active="settings" />

    <van-popup v-model:show="importShow" position="bottom" round style="padding: 16px;">
      <div style="text-align:center; font-weight:600; margin-bottom: 12px;">批量导入电脑文件夹</div>
      <van-cell-group inset>
        <van-field v-model="importPath" label="文件夹" placeholder="如 D:/照片/2027" />
      </van-cell-group>
      <div style="margin: 14px 4px 4px;">
        <van-button type="primary" block round :loading="importing" @click="startImport">开始导入</van-button>
      </div>
      <div style="text-align:center; color:#969799; font-size:12px; padding-bottom: 6px; line-height: 1.6;">
        递归扫描文件夹里的照片和视频，复制入库（原文件保留）。<br />
        更省事的方式：把文件丢进 D:/life_record_data/inbox，会自动导入。
      </div>
    </van-popup>
  </div>`,
};
