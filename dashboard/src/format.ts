import type { Status } from "./api";

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

export function money(amount: number): string {
  return dollars.format(amount);
}

export const STATUS_LABELS: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
};

export const STATUSES = Object.keys(STATUS_LABELS) as Status[];

/** Turn a code like "trip_delay" into a label like "Trip delay". */
export function label(code: string): string {
  const words = code.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Show the time of an ISO timestamp, such as "14:05:09". */
export function time(timestamp: string): string {
  return timestamp.slice(11, 19);
}
