/* 回收站：已删除内容可恢复 / 彻底删除 */
import { api, showConnProblem } from "../api.js";
import { goto } from "../store.js";

export default {
  data() {
    return { items: [], loading: false, loaded: false };
  },
  async created() {
    await this.load();
  },
  methods: {
    async load() {
      this.loading = true;
      try {
        const res = await api("/media/trash");
        this.items = res.items;
        this.loaded = true;
      } catch (e) {
        if (e.status === 0) showConnProblem(e, () => this.load());
      } finally {
        this.loading = false;
      }
    },
    fmt(item) {
      const d = new Date(item.taken_at);
      const p = n => String(n).padStart(2, "0");
      return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 ${p(d.getHours())}:${p(d.getMinutes())}`;
    },
    async restore(item) {
      try {
        await api(`/media/${item.id}/restore`, { method: "POST" });
        this.items = this.items.filter(i => i.id !== item.id);
        vant.showToast({ type: "success", message: "已恢复到时光相册" });
      } catch (e) {
        if (e.status !== 401) vant.showFailToast(e.message || "恢复失败");
      }
    },
    async purge(item) {
      try {
        await vant.showConfirmDialog({
          title: "彻底删除",
          message: "删除后文件将不可恢复，确定吗？",
          confirmButtonText: "彻底删除",
        });
      } catch (e) {
        return; // 用户取消
      }
      try {
        await api(`/media/${item.id}/purge`, { method: "DELETE" });
        this.items = this.items.filter(i => i.id !== item.id);
        vant.showToast({ type: "success", message: "已彻底删除" });
      } catch (e) {
        if (e.status !== 401) vant.showFailToast(e.message || "删除失败");
      }
    },
  },
  template: `
  <div class="page">
    <van-nav-bar title="回收站" left-arrow left-text="返回" @click-left="goto('settings')" />

    <van-notice-bar wrapable :scrollable="false" left-icon="info-o"
      text="移入回收站的内容随时可恢复；「彻底删除」会真正删除文件，不可恢复" />

    <van-list v-if="items.length" style="margin-top: 8px;">
      <div v-for="item in items" :key="item.id" class="trash-row">
        <img class="trash-thumb" :src="item.thumb_url" />
        <div class="trash-info">
          <div class="trash-date">{{ fmt(item) }}</div>
          <div class="trash-type">{{ item.type === 'video' ? '视频' : (item.is_live ? '实况照片' : '照片') }}</div>
        </div>
        <div class="trash-actions">
          <van-button size="small" round plain type="primary" @click="restore(item)">恢复</van-button>
          <van-button size="small" round plain type="danger" @click="purge(item)">彻底删除</van-button>
        </div>
      </div>
    </van-list>
    <van-empty v-else-if="loaded && !loading" image="search" description="回收站是空的" />

    <tab-bar active="settings" />
  </div>`,
};
