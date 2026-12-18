const paths = {
  bluetooth: "m6 6 12 11-6 5V2l6 5L6 18",
  history: "M3 11a9 9 0 1 1 2 7M3 4v7h6M12 7v5l3 2",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 5 2.2Q12 12.5 12 14m0 3v.1",
  wave: "M2 12h4l3-9 5 18 3-9h5",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  close: "m6 6 12 12M18 6 6 18",
  restart: "M3 11a9 9 0 1 1 2 7M3 4v7h6",
  check: "m4 12 5 5L20 6",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  list: "M6 4h12a2 2 0 0 1 2 2v14H4V6a2 2 0 0 1 2-2Zm2 5h8m-8 4h8m-8 4h4",
};
export function Icon({ name, size = 20 }: { name: keyof typeof paths; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.85"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[name]} />
    </svg>
  );
}
