## 字段类型规范

```json
{
  "name": "string",           // 参数标识符
  "type": "string",           // 数据类型：string|number|boolean|object|array
  "label": "string",          // 显示标签（默认使用 name）
  "widget": "string",         // 控件类型（默认根据 type 推断）
  "default": "any",           // 默认值
  "required": "boolean",      // 是否必填（默认 false）
  "options": "array",         // 选项列表（用于 select/radio）
  "children": "array",        // 嵌套参数（用于 group/object）
  "placeholder": "string",    // 建议新增：输入框占位符
  "min": "number",            // 建议新增：最小值（用于 number）
  "max": "number",            // 建议新增：最大值（用于 number）
  "step": "number",           // 建议新增：步长（用于 number）
  "rows": "number",           // 建议新增：行数（用于 textarea）
  "validation": {             // 建议新增：验证规则（可选）
    "pattern": "string",      // 正则表达式
    "message": "string"       // 错误提示
  }
}
```

## type 类型建议

- 字符串：string
- 数字：number
- 布尔值：boolean
- 对象：object
- 数组：array

##  widget 类型建议

- 文本：input, textarea, password
- 选择：select, radio, checkbox, switch
- 日期时间：date, time, datetime
- 文件：file, image, video, audio
- 组合：group, array（动态数组）

## options 建议

```json
{
    "options": [
        {
            "label": "string",      // 可选项展示名称
            "value": "any",         // 可选值值
            "desc": "string"        // 可选项描述
        },
                {
            "label": "string",      // 可选项展示名称
            "value": "any",         // 可选值值
            "desc": "string"        // 可选项描述
        }
    ]
}
```

## children 类型建议

```json
{
    "children": [
        {
            "name": "string",           // 参数标识符
            "type": "string",           // 数据类型：string|number|boolean|object|array
            "label": "string",          // 显示标签（默认使用 name）
            "widget": "string",         // 控件类型（默认根据 type 推断）
            "default": "any",           // 默认值
            "required": "boolean",      // 是否必填（默认 false）
            "options": "array",         // 选项列表（用于 select/radio）
            "children": "array",        // 嵌套参数（用于 group/object）
            "placeholder": "string",    // 建议新增：输入框占位符
            "min": "number",            // 建议新增：最小值（用于 number）
            "max": "number",            // 建议新增：最大值（用于 number）
            "step": "number",           // 建议新增：步长（用于 number）
            "rows": "number",           // 建议新增：行数（用于 textarea）
            "validation": {             // 建议新增：验证规则（可选）
                "pattern": "string",      // 正则表达式
                "message": "string"       // 错误提示
            }
        },
        {
            "name": "string",           // 参数标识符
            "type": "string",           // 数据类型：string|number|boolean|object|array
            "label": "string",          // 显示标签（默认使用 name）
            "widget": "string",         // 控件类型（默认根据 type 推断）
            "default": "any",           // 默认值
            "required": "boolean",      // 是否必填（默认 false）
            "options": "array",         // 选项列表（用于 select/radio）
            "children": "array",        // 嵌套参数（用于 group/object）
            "placeholder": "string",    // 建议新增：输入框占位符
            "min": "number",            // 建议新增：最小值（用于 number）
            "max": "number",            // 建议新增：最大值（用于 number）
            "step": "number",           // 建议新增：步长（用于 number）
            "rows": "number",           // 建议新增：行数（用于 textarea）
            "validation": {             // 建议新增：验证规则（可选）
                "pattern": "string",      // 正则表达式
                "message": "string"       // 错误提示
            }
        }
    ]
}
```