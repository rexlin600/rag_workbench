"use client"

import * as React from "react"
import { cn } from "@/lib/utils"
import { XIcon } from "lucide-react"
import { Dialog as SheetPrimitive } from "radix-ui"

function Sheet({ ...props }: React.ComponentProps<typeof SheetPrimitive.Root>) {
  return <SheetPrimitive.Root data-slot="sheet" {...props} />
}

function SheetTrigger({
  ...props
}: React.ComponentProps<typeof SheetPrimitive.Trigger>) {
  return <SheetPrimitive.Trigger data-slot="sheet-trigger" {...props} />
}

function SheetClose({
  ...props
}: React.ComponentProps<typeof SheetPrimitive.Close>) {
  return <SheetPrimitive.Close data-slot="sheet-close" {...props} />
}

function SheetPortal({
  ...props
}: React.ComponentProps<typeof SheetPrimitive.Portal>) {
  return <SheetPrimitive.Portal data-slot="sheet-portal" {...props} />
}

function SheetOverlay({
  className,
  ...props
}: React.ComponentProps<typeof SheetPrimitive.Overlay>) {
  return (
    <SheetPrimitive.Overlay
      data-slot="sheet-overlay"
      className={cn(
        "fixed inset-0 z-50 bg-black/50 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0",
        className
      )}
      {...props}
    />
  )
}

/* ── 抽屉层级与全局默认宽度 ─────────────────────────────────────────────
 * 右滑抽屉宽度默认按「叠放层级」取视口百分比：一级（页面直开）45vw、
 * 二级（抽屉上再开抽屉）42vw、三级 39vw，四级起 36vw 封底——层级越深略窄，
 * 底层抽屉左缘露出一条作为层级线索。宽档（wide 880 / xwide 1040）等显式
 * 宽度类仍是调用方的决定，检测到 w-* 或 max-w-* 前缀时不注入默认值。
 * 挂载序即叠放序（Radix Portal 后开者后挂载）；关闭任意一层后全量重算
 * 剩余层级（如中层关闭，顶层自动回升一级）。 */
const SHEET_WIDTH_BY_DEPTH = ["45vw", "42vw", "39vw", "36vw"]

type SheetDepthEntry = { el: HTMLElement; customWidth: boolean }

// Set 保持插入序 = 叠放序
const sheetDepthEntries = new Set<SheetDepthEntry>()

function applySheetDepths() {
  let depth = 0
  for (const entry of sheetDepthEntries) {
    const capped = Math.min(depth, SHEET_WIDTH_BY_DEPTH.length - 1)
    entry.el.dataset.drawerDepth = String(capped)
    if (!entry.customWidth) {
      const width = SHEET_WIDTH_BY_DEPTH[capped]
      entry.el.style.width = width
      entry.el.style.maxWidth = width
    }
    depth += 1
  }
}

// 调用方自带宽度意图（w-3/4、w-[…]、sm:max-w-[…]…）即视为显式宽度档
const SHEET_WIDTH_CLASS_RE = /(?:^|\s)(?:(?:sm|md|lg|xl|2xl):)*(?:max-)?w-\S/

function SheetContent({
  className,
  children,
  side = "right",
  showCloseButton = true,
  ...props
}: React.ComponentProps<typeof SheetPrimitive.Content> & {
  side?: "top" | "right" | "bottom" | "left"
  showCloseButton?: boolean
}) {
  const hasCustomWidth = typeof className === "string" && SHEET_WIDTH_CLASS_RE.test(className)
  const isSideSheet = side === "left" || side === "right"
  // 用 callback ref 注册（React 19.2 下父组件 useLayoutEffect 先于子节点 ref
  // 挂载执行，object ref 在 layout effect 时刻还是 null；callback ref 必然带着
  // DOM 节点触发，时序无忧）。注册/注销即全量重算各层宽度。
  // callback 必须身份稳定：内联箭头每次渲染换新引用会触发 React「摘下再挂上」，
  // 条目在 Set 里移位会打乱叠放序，故最新 props 经 ref 镜像读取。
  const latestPropsRef = React.useRef({ isSideSheet, hasCustomWidth })
  latestPropsRef.current = { isSideSheet, hasCustomWidth }
  const entryRef = React.useRef<SheetDepthEntry | null>(null)
  const depthRefCallback = React.useCallback((node: HTMLDivElement | null) => {
    if (node) {
      const { isSideSheet: sideSheet, hasCustomWidth: custom } = latestPropsRef.current
      if (sideSheet) {
        const entry: SheetDepthEntry = { el: node, customWidth: custom }
        entryRef.current = entry
        sheetDepthEntries.add(entry)
        applySheetDepths()
      }
      return
    }
    const entry = entryRef.current
    if (entry) {
      entryRef.current = null
      sheetDepthEntries.delete(entry)
      applySheetDepths()
    }
  }, [])
  return (
    <SheetPortal>
      <SheetOverlay />
      <SheetPrimitive.Content
        ref={depthRefCallback}
        data-slot="sheet-content"
        className={cn(
          "fixed z-50 flex flex-col gap-4 bg-background shadow-lg transition ease-in-out data-[state=closed]:animate-out data-[state=closed]:duration-300 data-[state=open]:animate-in data-[state=open]:duration-500",
          side === "right" &&
            "inset-y-0 right-0 h-full w-3/4 border-l data-[state=closed]:slide-out-to-right data-[state=open]:slide-in-from-right sm:max-w-sm",
          side === "left" &&
            "inset-y-0 left-0 h-full w-3/4 border-r data-[state=closed]:slide-out-to-left data-[state=open]:slide-in-from-left sm:max-w-sm",
          side === "top" &&
            "inset-x-0 top-0 h-auto border-b data-[state=closed]:slide-out-to-top data-[state=open]:slide-in-from-top",
          side === "bottom" &&
            "inset-x-0 bottom-0 h-auto border-t data-[state=closed]:slide-out-to-bottom data-[state=open]:slide-in-from-bottom",
          className
        )}
        {...props}
      >
        {children}
        {showCloseButton && (
          <SheetPrimitive.Close className="absolute top-4 right-4 rounded-xs opacity-70 ring-offset-background transition-opacity hover:opacity-100 focus:ring-2 focus:ring-ring focus:ring-offset-2 focus:outline-hidden disabled:pointer-events-none data-[state=open]:bg-secondary">
            <XIcon className="size-4" />
            <span className="sr-only">Close</span>
          </SheetPrimitive.Close>
        )}
      </SheetPrimitive.Content>
    </SheetPortal>
  )
}

function SheetHeader({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="sheet-header"
      className={cn("flex flex-col gap-1.5 p-4", className)}
      {...props}
    />
  )
}

function SheetFooter({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="sheet-footer"
      className={cn("mt-auto flex flex-col gap-2 p-4", className)}
      {...props}
    />
  )
}

function SheetTitle({
  className,
  ...props
}: React.ComponentProps<typeof SheetPrimitive.Title>) {
  return (
    <SheetPrimitive.Title
      data-slot="sheet-title"
      className={cn("font-semibold text-foreground", className)}
      {...props}
    />
  )
}

function SheetDescription({
  className,
  ...props
}: React.ComponentProps<typeof SheetPrimitive.Description>) {
  return (
    <SheetPrimitive.Description
      data-slot="sheet-description"
      className={cn("text-sm text-muted-foreground", className)}
      {...props}
    />
  )
}

export {
  Sheet,
  SheetTrigger,
  SheetClose,
  SheetContent,
  SheetHeader,
  SheetFooter,
  SheetTitle,
  SheetDescription,
}
