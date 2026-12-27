/* 时光：时间线相册（M2：照片+视频+实况+信息修正） */
import { api, chunkedUpload } from "../api.js";
import { store, goto } from "../store.js";

const CHUNK_THRESHOLD = 20 * 1024 * 1024; // 大于 20MB 走分片上传

export default {
  data() {
    return {
      months: [],
      selectedMonth: "",
      groups: [],
      page: 0,
      loading: false,
      finished: false,
      loadError: false,   // 加载失败（区别于"相册为空"）
      refreshing: false,
      showActions: false,
      viewerShow: false,
      viewerIndex: 0,
      uploading: false,
      // 编辑信息
      editShow: false,
      editForm: { id: null, shooter: "", date: "", time: "" },
      dateEditShow: false,
      timeEditShow: false,
      pickerDate: [],
      pickerTime: [],
      savingEdit: false,
    };
  },
  computed: {
    store() { return store; },
    navTitle() {
      return store.baby && store.baby.name ? `${store.baby.name}的时光` : "宝宝成长记";
    },
    babyIncomplete() {
      return !store.baby || !store.baby.birth_date;
    },
    flatItems() {
      return this.groups.flatMap(g => g.items);
    },
    currentItem() {
      return this.flatItems[this.viewerIndex] || null;
    },
    actions() {
      return [
        { name: "拍照上传", icon: "photograph", key: "camera" },
        { name: "从相册选择", icon: "photo-o", key: "album" },
      ];
    },
  },
  async created() {
    this.loadMonths();
    if (!store.baby) {
      try {
        const res = await api("/baby");
        store.baby = res.baby;
      } catch (e) { /* 未登录时 api 已跳转 */ }
    }
  },
  methods: {
    async loadMonths() {
      try {
        const res = await api("/media/months");
        this.months = res.months;
      } catch (e) { /* ignore */ }
    },
    monthLabel(m) {
      const [y, mo] = m.month.split("-");
      const base = `${y}年${Number(mo)}月`;
      return m.age_label ? `${base} · ${m.age_label}` : base;
    },
    async pickMonth(m) {
      if (this.selectedMonth === m) return;
      this.selectedMonth = m;
      this.groups = [];
      this.page = 0;
      this.finished = false;
      this.loadError = false;
      this.loading = true; // 期间 van-list 不会重复触发 load
      await this.loadPage();
    },
    async loadPage(isRetry = false) {
      if (this.finished || this._lock) return;
      this._lock = true; // 防止自动重试与 van-list 触发并发加载
      this.page += 1;
      try {
        const qs = this.selectedMonth ? `&month=${encodeURIComponent(this.selectedMonth)}` : "";
        const res = await api(`/media/timeline?page=${this.page}&page_size=60${qs}`);
        this.groups.push(...res.groups);
        this.finished = !res.has_more;
        this.loadError = false;
      } catch (e) {
        this.page -= 1;
        if (e.status !== 401) {
          this.loadError = true;
          // 首屏失败自动重试一次（应对 WiFi 瞬时抖动），仍失败则显示手动重试
          if (this.page === 0 && !isRetry) {
            this.loading = true;
            setTimeout(() => this.loadPage(true), 1500);
          }
        }
      } finally {
        this._lock = false;
        this.loading = false;
        this.refreshing = false;
      }
    },
    retryLoad() {
      if (this._lock) return;
      this.loading = true;
      this.loadPage(true);
    },
    async onRefresh() {
      this.refreshing = true;
      this.page = 1;
      try {
        const qs = this.selectedMonth ? `&month=${encodeURIComponent(this.selectedMonth)}` : "";
        const res = await api(`/media/timeline?page=1&page_size=60${qs}`);
        this.groups = res.groups;
        this.finished = !res.has_more;
        this.loadError = false;
        this.loading = false;
      } catch (e) {
        if (e.status !== 401) {
          if (this.groups.length === 0) this.loadError = true;
          else vant.showFailToast("刷新失败");
        }
      } finally {
        this.refreshing = false;
      }
    },
    openViewer(item) {
      this.viewerIndex = Math.max(this.flatItems.indexOf(item), 0);
      this.viewerShow = true;
    },
    closeViewer() {
      this.viewerShow = false;
    },
    prev() {
      if (this.viewerIndex > 0) this.viewerIndex -= 1;
    },
    next() {
      if (this.viewerIndex < this.flatItems.length - 1) this.viewerIndex += 1;
    },
    onAction(action) {
      this.showActions = false;
      this.$nextTick(() => {
        const input = action.key === "camera" ? this.$refs.cameraInput : this.$refs.albumInput;
        if (input) input.click();
      });
    },
    async onFiles(ev) {
      const files = Array.from(ev.target.files || []);
      ev.target.value = "";
      if (!files.length || this.uploading) return;
      await this.uploadFiles(files);
    },
    async uploadFiles(files) {
      this.uploading = true;
      const total = files.length;
      let done = 0;
      const toast = vant.showLoadingToast({
        message: `上传中 0/${total}`,
        forbidClick: true,
        duration: 0,
      });
      const setMsg = text => { toast.message = text; };
      try {
        const small = files.filter(f => f.size <= CHUNK_THRESHOLD);
        const large = files.filter(f => f.size > CHUNK_THRESHOLD);
        const results = [];

        if (small.length) {
          const form = new FormData();
          small.forEach(f => form.append("files", f));
          const res = await api("/media/upload", { method: "POST", form });
          results.push(...res.results);
          done += small.length;
          setMsg(`上传中 ${done}/${total}`);
        }
        for (const f of large) {
          setMsg(`大文件分片上传 ${done + 1}/${total}：${f.name}`);
          const r = await chunkedUpload(f, pct => setMsg(`大文件上传 ${done + 1}/${total} ${pct}%`));
          results.push(r);
          done += 1;
          setMsg(`上传中 ${done}/${total}`);
        }

        vant.closeToast();
        const added = results.filter(r => r.status === "added").length;
        const dup = results.filter(r => r.status === "duplicate").length;
        const errors = results.filter(r => r.status === "error");

        let msg = added ? `新增 ${added} 个文件` : "";
        if (dup) msg += (msg ? "，" : "") + `${dup} 个重复已跳过`;
        if (msg) vant.showToast({ type: "success", message: msg });
        if (errors.length) {
          setTimeout(() => vant.showToast({
            message: `${errors[0].reason}${errors.length > 1 ? `（共${errors.length}个失败）` : ""}`,
            duration: 3500,
          }), msg ? 1200 : 0);
        }

        await Promise.all([this.onRefresh(), this.loadMonths()]);
      } catch (e) {
        vant.closeToast();
        if (e.status === 0) {
          vant.showConfirmDialog({
            title: "上传中断",
            message: (e.message || "网络连接失败") + "\n\n请检查电脑上的服务窗口是否还开着，然后重试。",
            confirmButtonText: "重新上传",
            cancelButtonText: "知道了",
          }).then(() => this.uploadFiles(files)).catch(() => {});
        } else if (e.status !== 401) {
          vant.showFailToast(e.message || "上传失败");
        }
      } finally {
        this.uploading = false;
      }
    },
    goBaby() {
      goto("baby");
    },
    // ---- 编辑信息 ----
    async openEdit() {
      const item = this.currentItem;
      if (!item) return;
      try {
        const detail = await api(`/media/${item.id}/detail`);
        const [d, t] = detail.taken_at.split("T");
        this.editForm = {
          id: detail.id,
          shooter: detail.shooter || "",
          date: d,
          time: t.slice(0, 5),
        };
        this.pickerDate = d.split("-");
        this.pickerTime = t.slice(0, 5).split(":");
        this.editShow = true;
      } catch (e) {
        if (e.status !== 401) vant.showFailToast("获取信息失败");
      }
    },
    onEditDateConfirm({ selectedValues }) {
      this.editForm.date = selectedValues.join("-");
      this.dateEditShow = false;
    },
    onEditTimeConfirm({ selectedValues }) {
      this.editForm.time = selectedValues.join(":");
      this.timeEditShow = false;
    },
    async saveEdit() {
      if (this.savingEdit) return;
      this.savingEdit = true;
      try {
        await api(`/media/${this.editForm.id}`, {
          method: "PATCH",
          body: {
            taken_at: `${this.editForm.date}T${this.editForm.time}:00`,
            shooter: this.editForm.shooter,
          },
        });
        // 本地更新并刷新排序
        const item = this.flatItems.find(i => i.id === this.editForm.id);
        if (item) item.taken_at = `${this.editForm.date}T${this.editForm.time}:00`;
        this.editShow = false;
        vant.showToast({ type: "success", message: "已修改" });
        await Promise.all([this.onRefresh(), this.loadMonths()]);
      } catch (e) {
        if (e.status === 0) {
          vant.showConfirmDialog({
            title: "无法连接到服务", message: "请检查电脑上的服务窗口是否开着",
            confirmButtonText: "重试",
          }).then(() => this.saveEdit()).catch(() => {});
        } else if (e.status !== 401) {
          vant.showFailToast(e.message || "修改失败");
        }
      } finally {
        this.savingEdit = false;
      }
    },
  },
  template: `
  <div class="page">
    <van-nav-bar :title="navTitle" />

    <van-notice-bar v-if="babyIncomplete" wrapable :scrollable="false" left-icon="info-o"
      @click="goBaby" text="先去「宝宝」填写姓名和出生日期，时间线会显示当时的月龄" />

    <div class="month-bar" v-if="months.length">
      <div class="month-chip" :class="{ active: selectedMonth === '' }" @click="pickMonth('')">全部</div>
      <div v-for="m in months" :key="m.month" class="month-chip"
        :class="{ active: selectedMonth === m.month }" @click="pickMonth(m.month)">
        {{ monthLabel(m) }}
      </div>
    </div>

    <van-pull-refresh v-model="refreshing" @refresh="onRefresh">
      <van-list v-model:loading="loading" :finished="finished" finished-text="— 没有更多了 —" @load="loadPage">
        <div v-for="g in groups" :key="g.date" class="day-group">
          <div class="day-header">
            <span class="day-date">{{ g.date_text }}</span>
            <span class="day-age" v-if="g.age_text">{{ g.age_text }}</span>
            <span class="day-week">{{ g.weekday }}</span>
          </div>
          <div class="thumb-grid">
            <div v-for="item in g.items" :key="item.id" class="thumb-wrap">
              <img class="thumb" :src="item.thumb_url" loading="lazy" @click="openViewer(item)" />
              <span v-if="item.type === 'video'" class="thumb-badge video">▶</span>
              <span v-if="item.is_live" class="thumb-badge live">实况</span>
              <span v-if="item.process_status === 'pending'" class="thumb-badge processing">…</span>
            </div>
          </div>
        </div>
        <div v-if="loadError && !loading" class="load-error" @click="retryLoad">
          <van-icon name="replay" />
          <span>加载失败，点击重试</span>
        </div>
        <van-empty v-else-if="!loading && finished && !loadError && groups.length === 0" image="search"
          description="还没有照片，点右下角 ＋ 上传吧" />
      </van-list>
    </van-pull-refresh>

    <div class="fab" @click="showActions = true">＋</div>
    <van-action-sheet v-model:show="showActions" :actions="actions" cancel-text="取消" @select="onAction" />

    <input ref="albumInput" type="file" accept="image/*,video/*" multiple hidden @change="onFiles" />
    <input ref="cameraInput" type="file" accept="image/*" capture="environment" hidden @change="onFiles" />

    <!-- 自研查看器：支持视频播放 / 实况 / 编辑信息 -->
    <div v-if="viewerShow && currentItem" class="lr-viewer">
      <div class="lr-viewer-top">
        <span class="lr-viewer-close" @click="closeViewer">✕</span>
        <span class="lr-viewer-counter">{{ viewerIndex + 1 }} / {{ flatItems.length }}</span>
      </div>
      <div class="lr-viewer-stage">
        <video v-if="currentItem.type === 'video'" class="lr-viewer-media"
          :src="currentItem.preview_url || currentItem.original_url" controls playsinline></video>
        <img v-else class="lr-viewer-media" :src="currentItem.medium_url" @click="next" />
        <div class="lr-viewer-zone left" @click.stop="prev"></div>
        <div class="lr-viewer-zone right" @click.stop="next"></div>
      </div>
      <div class="lr-viewer-bar">
        <span v-if="currentItem.is_live" class="lr-badge">实况</span>
        <span v-if="currentItem.type === 'video' && currentItem.process_status === 'pending'"
          class="lr-badge processing">转码中，稍后可播放</span>
        <span style="flex: 1;"></span>
        <span class="lr-viewer-btn" @click="openEdit">编辑信息</span>
        <a class="lr-viewer-btn" :href="currentItem.original_url" download>下载原图</a>
      </div>
    </div>

    <!-- 编辑信息弹层 -->
    <van-popup v-model:show="editShow" position="bottom" round style="padding: 16px;">
      <div style="text-align:center; font-weight:600; margin-bottom: 12px;">编辑信息</div>
      <van-cell-group inset>
        <van-field v-model="editForm.shooter" label="拍摄者" placeholder="如：妈妈 / 爸爸 / 爷爷" maxlength="20" />
        <van-field label="拍摄日期" :model-value="editForm.date" readonly is-link @click="dateEditShow = true" />
        <van-field label="拍摄时间" :model-value="editForm.time" readonly is-link @click="timeEditShow = true" />
      </van-cell-group>
      <div style="margin: 14px 4px 4px;">
        <van-button type="primary" block round :loading="savingEdit" @click="saveEdit">保存修改</van-button>
      </div>
      <div style="text-align:center; color:#969799; font-size:12px; padding-bottom: 6px;">
        修正拍摄时间后，照片会自动归位到正确的日期
      </div>
    </van-popup>
    <van-popup v-model:show="dateEditShow" position="bottom" round>
      <van-date-picker v-model="pickerDate" title="拍摄日期" :min-date="new Date(2020, 0, 1)"
        :max-date="new Date(2035, 11, 31)" @confirm="onEditDateConfirm" @cancel="dateEditShow = false" />
    </van-popup>
    <van-popup v-model:show="timeEditShow" position="bottom" round>
      <van-time-picker v-model="pickerTime" title="拍摄时间" @confirm="onEditTimeConfirm" @cancel="timeEditShow = false" />
    </van-popup>

    <tab-bar active="timeline" />
  </div>`,
};
