/**
 * 参数定义类型
 */

import type { JsonValue } from './common'

export interface ParameterOption {
  label: string
  value: JsonValue
  desc?: string
}

export interface ParameterValidation {
  pattern?: string
  message?: string
}

export interface ParameterDefinition {
  name: string
  type: 'string' | 'number' | 'boolean' | 'object' | 'array'
  label?: string
  widget?:
    | 'input'
    | 'textarea'
    | 'password'
    | 'select'
    | 'radio'
    | 'checkbox'
    | 'switch'
    | 'date'
    | 'time'
    | 'datetime'
    | 'file'
    | 'image'
    | 'video'
    | 'audio'
    | 'group'
    | 'array'
  default?: JsonValue
  required?: boolean
  options?: ParameterOption[]
  children?: ParameterDefinition[]
  placeholder?: string
  min?: number
  max?: number
  step?: number
  rows?: number
  validation?: ParameterValidation
  description?: string
  disabled?: boolean  // 是否禁用此参数
  readonly?: boolean  // 是否只读此参数
  disabledReason?: string  // 禁用原因（用于提示用户）
}

export type ParameterValue = Record<string, JsonValue>
