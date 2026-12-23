// Iconos de trazo propios, en una caja de 24 x 24.
const PATHS = {
  new: "M6 3h8l5 5v13H6zM14 3v5h5M12.500 11.500v6M9.500 14.500h6",
  open: "M3 19V6a1 1 0 0 1 1-1h5l2 2h8a1 1 0 0 1 1 1v2M3 19l3-9h16l-3 9z",
  save: "M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6",
  undo: "M8 5L4 9l4 4M4 9h10a5 5 0 0 1 0 10h-4",
  redo: "M16 5l4 4-4 4M20 9H10a5 5 0 0 0 0 10h4",
  moon: "M20 14.5A8 8 0 0 1 9.500 4a8 8 0 1 0 10.500 10.500z",
  sun: "M12 16.500a4.500 4.500 0 1 0 0-9 4.500 4.500 0 0 0 0 9zM12 2v2.500M12 19.500V22M2 12h2.500M19.500 12H22M5 5l1.700 1.700M17.300 17.300L19 19M19 5l-1.700 1.700M6.700 17.300L5 19",
  chevron: "M7 10l5 5 5-5",
  bold: "M7 5h6a3.500 3.500 0 0 1 0 7H7zM7 12h7a3.500 3.500 0 0 1 0 7H7z",
  italic: "M10 5h7M7 19h7M14 5l-4 14",
  underline: "M7 4v7a5 5 0 0 0 10 0V4M6 20h12",
  strike:
    "M4 12h16M16.500 8c0-2-2-3-4.500-3S7.500 6.200 7.500 8.200c0 1.500 1 2.600 2.500 3.300M7.500 16c0 2 2 3 4.500 3s4.500-1.200 4.500-3.200c0-.8-.3-1.500-.8-2",
  color: "M7 15l5-11 5 11M8.800 11h6.400",
  fill: "M10 4l7.500 7.500-6.500 6.500a1.500 1.500 0 0 1-2 0L4.500 13.500a1.500 1.500 0 0 1 0-2zM5 12h12M20 13c1 1.500 1.500 2.300 1.500 3a1.500 1.500 0 0 1-3 0c0-.7.500-1.500 1.500-3z",
  borders: "M4 4h16v16H4zM12 4v16M4 12h16",
  borderOutside: "M4 4h16v16H4zM12 8v.01M12 12v.01M12 16v.01M8 12v.01M16 12v.01",
  borderThick: "M4 4h16v16H4zM5.200 5.200h13.600v13.600H5.200z",
  borderBottom: "M4 20h16M4 4v.01M12 4v.01M20 4v.01M4 12v.01M12 12v.01M20 12v.01",
  borderTop: "M4 4h16M4 20v.01M12 20v.01M20 20v.01M4 12v.01M12 12v.01M20 12v.01",
  borderLeft: "M4 4v16M20 4v.01M20 12v.01M20 20v.01M12 4v.01M12 12v.01M12 20v.01",
  borderRight: "M20 4v16M4 4v.01M4 12v.01M4 20v.01M12 4v.01M12 12v.01M12 20v.01",
  borderDouble: "M4 20h16M4 16.500h16M4 4v.01M12 4v.01M20 4v.01M4 10v.01M12 10v.01M20 10v.01",
  borderNone:
    "M4 4v.01M12 4v.01M20 4v.01M4 12v.01M12 12v.01M20 12v.01M4 20v.01M12 20v.01M20 20v.01",
  alignLeft: "M4 6h16M4 10h10M4 14h16M4 18h10",
  alignCenter: "M4 6h16M7 10h10M4 14h16M7 18h10",
  alignRight: "M4 6h16M10 10h10M4 14h16M10 18h10",
  alignTop: "M4 4h16M12 20V8M8 12l4-4 4 4",
  alignMiddle:
    "M4 12h16M12 2v6M9.500 6L12 8.500 14.500 6M12 22v-6M9.500 18l2.500-2.500 2.500 2.500",
  alignBottom: "M4 20h16M12 4v12M8 12l4 4 4-4",
  wrap: "M4 5h16M4 12h13a3.500 3.500 0 0 1 0 7h-4M15 16.500L12.500 19l2.500 2.500M4 19h4",
  indentLess: "M4 5h16M11 10h9M11 14h9M4 19h16M7 9.500L4 12l3 2.500",
  indentMore: "M4 5h16M11 10h9M11 14h9M4 19h16M4 9.500L7 12l-3 2.500",
  merge:
    "M4 5h16v14H4zM4 9h16M4 15h16M7 12h3.500M17 12h-3.500M9 10.500l1.500 1.500L9 13.500M15 10.500L13.500 12l1.500 1.500",
  decimalsMore:
    "M4 11v.01M9 6a2 2 0 0 1 4 0v3a2 2 0 0 1-4 0zM16 6a2 2 0 0 1 4 0v3a2 2 0 0 1-4 0zM5 18h13M15 15l3 3-3 3",
  decimalsLess: "M8 11v.01M13 6a2 2 0 0 1 4 0v3a2 2 0 0 1-4 0zM19 18H6M9 15l-3 3 3 3",
};

export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
