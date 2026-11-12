<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  modelValue: { type: String, default: '' },
  label: { type: String, default: '' },
  type: { type: String, default: 'text' }, // text | password | email
  placeholder: { type: String, default: '' },
  error: { type: String, default: '' },
  hint: { type: String, default: '' },
  textarea: { type: Boolean, default: false },
  rows: { type: Number, default: 4 },
  maxlength: { type: Number, default: undefined },
})

const emit = defineEmits(['update:modelValue', 'blur'])

const revealed = ref(false)
const inputType = computed(() =>
  props.type === 'password' && !revealed.value ? 'password' : props.type === 'password' ? 'text' : props.type,
)

function onInput(event) {
  emit('update:modelValue', event.target.value)
}
</script>

<template>
  <label class="field" :class="{ invalid: error }">
    <span v-if="label" class="label">{{ label }}</span>

    <div class="control">
      <textarea
        v-if="textarea"
        class="input area"
        :value="modelValue"
        :placeholder="placeholder"
        :rows="rows"
        :maxlength="maxlength"
        @input="onInput"
        @blur="emit('blur', $event)"
      />
      <input
        v-else
        class="input"
        :type="inputType"
        :value="modelValue"
        :placeholder="placeholder"
        :maxlength="maxlength"
        @input="onInput"
        @blur="emit('blur', $event)"
      />

      <button
        v-if="type === 'password'"
        class="eye"
        type="button"
        :aria-pressed="revealed"
        @click="revealed = !revealed"
      >
        {{ revealed ? '隐藏' : '显示' }}
      </button>
    </div>

    <span v-if="error" class="msg error">{{ error }}</span>
    <span v-else-if="hint" class="msg hint">{{ hint }}</span>
  </label>
</template>

<style scoped>
.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.label {
  font-size: 13px;
  color: var(--ink-58);
}

.control {
  position: relative;
  display: flex;
  align-items: center;
}

.input {
  width: 100%;
  min-height: 44px;
  padding: 0 10px;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--control-line);
  border-radius: var(--r-input);
  outline: none;
  transition: border-color .15s, background .15s;
}

.input::placeholder {
  color: var(--ink-40);
}

.input:focus {
  border-color: var(--accent);
  background: #fff;
}

.area {
  height: auto;
  padding: 10px;
  line-height: 1.6;
  resize: vertical;
}

.invalid .input {
  border-color: var(--danger);
}

.eye {
  position: absolute;
  right: 8px;
  font-size: 11px;
  color: var(--ink-40);
}

.eye:hover {
  color: var(--accent);
}

.msg {
  font-size: 11px;
  line-height: 1.5;
}

.error {
  color: var(--danger);
}

.hint {
  color: var(--ink-40);
}
</style>
