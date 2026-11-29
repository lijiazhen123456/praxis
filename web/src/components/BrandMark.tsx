import { PRODUCT_TITLE } from "@/lib/brand";
/**
 * Praxis 品牌标记
 * 设计理念：一天留一个点，点在上升的轨迹上由小变大——日积月累、螺旋上升。
 * 最后一颗（今天）最亮，其余依次淡入；小尺寸仍可辨认，可直接作站点图标。
 */
export default function BrandMark({
  size = 26,
  className = "",
  glow = false,
  motion = false,
}: {
  size?: number;
  className?: string;
  glow?: boolean;
  motion?: boolean;
}) {
  const id = "praxis-mark";
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      role="img"
      aria-label={PRODUCT_TITLE}
      className={`brand-mark${motion ? " brand-mark-motion" : ""} ${className}`.trim()}
      style={glow ? { filter: "drop-shadow(0 8px 20px rgba(107,110,240,.45))" } : undefined}
    >
      <defs>
        <linearGradient id={id} x1="2" y1="1" x2="30" y2="31" gradientUnits="userSpaceOnUse">
          <stop stopColor="#8E93FF" />
          <stop offset="0.55" stopColor="#5B57D8" />
          <stop offset="1" stopColor="#3B34A8" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="30" height="30" rx="8.4" fill={`url(#${id})`} />
      {/* 上升轨迹：一条细弧，暗示螺旋向上的走向 */}
      <path
        d="M7.6 24.2c4.2-.4 5.1-5.6 9-6.1 2.7-.3 3.6 2.1 5.4 1.6"
        stroke="#fff"
        strokeWidth="1.3"
        strokeLinecap="round"
        opacity="0.32"
      />
      <circle className="brand-dot brand-dot-1" cx="8.2" cy="23.6" r="1.5" fill="#fff" opacity="0.55" />
      <circle className="brand-dot brand-dot-2" cx="13" cy="20.4" r="1.9" fill="#fff" opacity="0.7" />
      <circle className="brand-dot brand-dot-3" cx="18.4" cy="16.8" r="2.3" fill="#fff" opacity="0.86" />
      <circle className="brand-dot brand-dot-4 brand-dot-today" cx="23.4" cy="12.4" r="2.9" fill="#fff" />
    </svg>
  );
}
