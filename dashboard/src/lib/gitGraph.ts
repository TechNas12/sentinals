// Lays out a git commit graph: which column each commit's dot sits in, and the
// line segments joining commits to their parents. Commits must already be in
// topological order (children before parents), newest first.

export type GraphCommit = {
  sha: string;
  parents: string[];
};

export type GraphNode = { row: number; col: number; color: number };

// A line from (row1, col1) down to (row2, col2). row2 may be rows.length for a
// line that runs off the bottom (its parent is older than the commits shown).
export type GraphEdge = { row1: number; col1: number; row2: number; col2: number; color: number };

export type GraphLayout = { nodes: GraphNode[]; edges: GraphEdge[]; columns: number };

type Lane = { sha: string; color: number; from: number[] };

export function layoutGraph(commits: GraphCommit[]): GraphLayout {
  const shown = new Set(commits.map((c) => c.sha));
  const lanes: (Lane | null)[] = [];
  const nodes: GraphNode[] = [];
  const edges: GraphEdge[] = [];
  let nextColor = 0;
  let columns = 0;

  const freeSlot = () => {
    const i = lanes.indexOf(null);
    return i === -1 ? lanes.length : i;
  };

  commits.forEach((commit, row) => {
    // Lanes that were waiting for this commit converge on its dot.
    const waiting = lanes.flatMap((l, i) => (l?.sha === commit.sha ? [i] : []));
    const col = waiting.length ? waiting[0] : freeSlot();
    const color = waiting.length ? lanes[col]!.color : nextColor++;

    // Finish every line coming down from the previous row.
    lanes.forEach((lane, i) => {
      if (!lane) return;
      const toCol = lane.sha === commit.sha ? col : i;
      for (const from of lane.from) {
        edges.push({ row1: row - 1, col1: from, row2: row, col2: toCol, color: lane.color });
      }
      lane.from = [i];
    });
    for (const i of waiting) lanes[i] = null;

    nodes.push({ row, col, color });

    const parents = commit.parents.filter((p) => shown.has(p));
    const offScreen = commit.parents.length > 0 && parents.length === 0;

    // First parent continues this commit's lane.
    if (parents.length > 0) {
      lanes[col] = { sha: parents[0], color, from: [col] };
    }
    // Other parents (merges): join an existing lane for that parent, or open a new one.
    for (const p of parents.slice(1)) {
      const existing = lanes.findIndex((l) => l?.sha === p);
      if (existing !== -1) {
        lanes[existing]!.from.push(col);
      } else {
        const slot = freeSlot();
        lanes[slot] = { sha: p, color: nextColor++, from: [col] };
      }
    }
    // Parent is older than what we fetched: draw a short line off the bottom.
    if (offScreen) {
      edges.push({ row1: row, col1: col, row2: row + 0.5, col2: col, color });
    }

    // Trailing empty lanes don't count toward the width.
    while (lanes.length && lanes[lanes.length - 1] === null) lanes.pop();
    columns = Math.max(columns, col + 1, lanes.length);
  });

  // Lanes still open at the end lead to commits beyond the list.
  const last = commits.length - 1;
  lanes.forEach((lane, i) => {
    if (!lane) return;
    for (const from of lane.from) {
      edges.push({ row1: last, col1: from, row2: last + 0.5, col2: i, color: lane.color });
    }
  });

  return { nodes, edges, columns };
}
