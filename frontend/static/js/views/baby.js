/* 宝宝：宝宝信息档案（独立页，从设置页拆出） */
import { api, showConnProblem } from "../api.js";
import { store, goto } from "../store.js";

export default {
  data() {
    return {
      form: { name: "", gender: "女", birthDate: "", birth_height_cm: "", birth_weight_kg: "" },
      genderShow: false,
      dateShow: false,
      pickerDate: [],
      savingBaby: false,
    };
  },
  computed: {
    store() { return store; },
    // Vant 4 Picker 需要 {text, value} 对象数组，纯字符串会抛异常
    genderColumns() {
      return [
        { text: "女", value: "女" },
        { text: "男", value: "男" },
        { text: "保密", value: "保密" },
      ];
    },
    birthText() {
      return this.form.birthDate || "";
    },
    minDate() { return new Date(2020, 0, 1); },
    maxDate() { return new Date(2035, 11, 31); },
  },
  created() {
    this.fillForm();
    if (!store.baby) {
      api("/baby")
        .then(res => {
          store.baby = res.baby;
          this.fillForm();
        })
        .catch(() => {});
    }
  },
  methods: {
    fillForm() {
      const b = store.baby;
      if (!b) return;
      this.form.name = b.name || "";
      this.form.gender = b.gender || "女";
      this.form.birthDate = b.birth_date || "";
      this.form.birth_height_cm = b.birth_height_cm ?? "";
      this.form.birth_weight_kg = b.birth_weight_kg ?? "";
      if (b.birth_date) {
        const [y, m, d] = b.birth_date.split("-");
        this.pickerDate = [y, String(Number(m)).padStart(2, "0"), String(Number(d)).padStart(2, "0")];
      } else {
        this.pickerDate = [];
      }
    },
    openDatePicker() {
      // 未选过日期时默认定位到今天，避免落在 min-date（2020年）
      if (!this.pickerDate || this.pickerDate.length === 0) {
        const now = new Date();
        this.pickerDate = [
          String(now.getFullYear()),
          String(now.getMonth() + 1).padStart(2, "0"),
          String(now.getDate()).padStart(2, "0"),
        ];
      }
      this.dateShow = true;
    },
    async saveBaby() {
      if (!this.form.name.trim()) {
        vant.showToast("请先填写宝宝的小名");
        return;
      }
      this.savingBaby = true;
      try {
        const res = await api("/baby", {
          method: "PUT",
          body: {
            name: this.form.name.trim(),
            gender: this.form.gender,
            birth_date: this.form.birthDate || null,
            birth_height_cm: this.form.birth_height_cm === "" ? null : Number(this.form.birth_height_cm),
            birth_weight_kg: this.form.birth_weight_kg === "" ? null : Number(this.form.birth_weight_kg),
          },
        });
        store.baby = res.baby;
        this.fillForm();
        vant.showToast({ type: "success", message: "已保存" });
      } catch (e) {
        if (e.status === 0) {
          showConnProblem(e, () => this.saveBaby());
        } else if (e.status === 422) {
          // 后端校验不通过（如身高体重数值超范围），给出人话提示
          vant.showFailToast("填写的信息超出合理范围，请检查身高(0~120cm)和体重(0~30kg)");
        } else if (e.status !== 401) {
          vant.showFailToast(e.message || "保存失败");
        }
      } finally {
        this.savingBaby = false;
      }
    },
    onDateConfirm({ selectedValues }) {
      this.form.birthDate = selectedValues.join("-");
      this.dateShow = false;
    },
    onGenderConfirm({ selectedOptions }) {
      this.form.gender = selectedOptions[0]?.text || this.form.gender;
      this.genderShow = false;
    },
  },
  template: `
  <div class="page">
    <van-nav-bar title="宝宝" />

    <van-cell-group inset style="margin-top: 12px;">
      <van-cell title="宝宝现在" :value="store.baby ? store.baby.age_now : '—'" />
    </van-cell-group>

    <van-form @submit="saveBaby">
      <van-cell-group inset style="margin-top: 12px;">
        <van-field v-model="form.name" label="小名" placeholder="宝宝的小名（必填）" maxlength="20"
          :rules="[{ required: true, message: '请填写宝宝的小名' }]" />
        <van-field label="性别" :model-value="form.gender" readonly is-link @click="genderShow = true" />
        <van-field label="出生日期" :model-value="birthText" placeholder="点击选择（建议填写）"
          readonly is-link @click="openDatePicker" />
        <van-field v-model="form.birth_height_cm" type="number" label="出生身高(cm)" placeholder="选填，如 50.0" />
        <van-field v-model="form.birth_weight_kg" type="number" label="出生体重(kg)" placeholder="选填，如 3.25" />
      </van-cell-group>
      <div style="margin: 16px;">
        <van-button type="primary" block round :loading="savingBaby" native-type="submit">保存宝宝信息</van-button>
      </div>
    </van-form>

    <div class="settings-section-title">这些信息用来计算月龄和生长曲线，只有全家人能看到</div>

    <van-popup v-model:show="genderShow" position="bottom" round>
      <van-picker title="性别" :columns="genderColumns" @confirm="onGenderConfirm" @cancel="genderShow = false" />
    </van-popup>
    <van-popup v-model:show="dateShow" position="bottom" round>
      <van-date-picker v-model="pickerDate" title="出生日期" :min-date="minDate" :max-date="maxDate"
        @confirm="onDateConfirm" @cancel="dateShow = false" />
    </van-popup>

    <tab-bar active="baby" />
  </div>`,
};
