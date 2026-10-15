/** 全局分页契约：每页条数可选范围与默认值（对齐后端 PaginationParams 的 le=200 上限）。 */
export const PAGE_SIZE_OPTIONS = [10, 20, 50, 100, 200] as const

export const DEFAULT_PAGE_SIZE = 20
