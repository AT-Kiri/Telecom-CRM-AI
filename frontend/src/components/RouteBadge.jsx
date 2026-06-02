/**
 * components/RouteBadge.jsx — 路由标识标签
 *
 * 显示当前是哪类 Agent 在响应，例如"套餐咨询"、"故障诊断"
 *
 * props:
 *   route: string  — 路由名称（中文），如 "套餐咨询"
 */

// 路由名 → 颜色映射
const ROUTE_COLORS = {
  "套餐咨询": "blue",
  "账单缴费": "cyan",
  "故障诊断": "orange",
  "携号转网": "purple",
  "流失预警": "red",
  "通用": "default",
};

export default function RouteBadge({ route }) {
  if (!route) return null;

  const color = ROUTE_COLORS[route] || "default";

  // 内联样式 — 一个带颜色的小标签
  const style = {
    display: "inline-block",
    fontSize: 11,
    padding: "1px 8px",
    borderRadius: 10,
    color: "#fff",
    backgroundColor:
      color === "blue"
        ? "#1677ff"
        : color === "cyan"
        ? "#13c2c2"
        : color === "orange"
        ? "#fa8c16"
        : color === "purple"
        ? "#722ed1"
        : color === "red"
        ? "#ff4d4f"
        : "#d9d9d9",
    marginBottom: 4,
  };

  return <span style={style}>{route}</span>;
}
