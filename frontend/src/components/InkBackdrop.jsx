export default function InkBackdrop() {
  return (
    <div className="ink-backdrop" aria-hidden="true">
      <svg
        className="ink-backdrop-mountains"
        viewBox="0 0 1440 620"
        fill="none"
        preserveAspectRatio="xMaxYMax slice"
      >
        <defs>
          <linearGradient
            id="mountain-wash"
            x1="0"
            y1="210"
            x2="0"
            y2="620"
            gradientUnits="userSpaceOnUse"
          >
            <stop stopColor="#71817b" stopOpacity="0.17" />
            <stop offset="1" stopColor="#9aa8a2" stopOpacity="0" />
          </linearGradient>
          <linearGradient
            id="mountain-near"
            x1="0"
            y1="355"
            x2="0"
            y2="620"
            gradientUnits="userSpaceOnUse"
          >
            <stop stopColor="#586d63" stopOpacity="0.14" />
            <stop offset="1" stopColor="#8d9d94" stopOpacity="0.01" />
          </linearGradient>
        </defs>
        <path
          d="M0 494c93-28 146-100 221-86 71 13 95-46 151-92 49-40 54-109 105-96 39 10 51 75 84 91 23 11 39-15 66-4 47 19 81 104 121 100 37-4 79-116 113-105 35 12 58 90 88 90 27 0 40-43 64-25 30 23 37 97 82 93 55-5 79-68 120-50 46 20 73 63 125 68v142H0Z"
          fill="url(#mountain-wash)"
        />
        <path
          d="M303 620c62-34 82-63 130-77 59-17 80-72 124-62 32 8 43-25 65-50 24-28 34-74 58-71 34 5 46 88 75 96 26 7 36-25 54-13 43 28 61 91 110 75 45-14 62-75 93-66 32 10 48 62 78 55 34-8 55-48 84-35 63 28 102 66 166 67v81Z"
          fill="url(#mountain-near)"
        />
        <path
          d="m456 259 20-27 22 47m161 132 20-37 22 48"
          stroke="#536b5e"
          strokeOpacity="0.1"
          strokeWidth="1.2"
          strokeLinecap="round"
        />
        <path
          d="M850 525c118-7 242 19 360 2m-442 42c151-15 287 17 460-3"
          stroke="#788c80"
          strokeOpacity="0.1"
          strokeLinecap="round"
        />
      </svg>
    </div>
  );
}
