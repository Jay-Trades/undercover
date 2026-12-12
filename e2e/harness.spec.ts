import { expect, test } from "@playwright/test";

// Only this test creates runs, since the queue page shows the latest one.
test("the queue page shows the run's to-do list as it's ticked off", async ({
  page,
  request,
}) => {
  const response = await request.post("/api/runs", { data: { cap: 2 } });
  const run = (await response.json()) as { run_id: number };
  const todos = (first: string) => ({
    todos: [
      { text: "Work CLM-1010", status: first },
      { text: "Work CLM-1011", status: "pending" },
    ],
  });
  await request.put(`/api/runs/${String(run.run_id)}/todos`, {
    data: todos("in_progress"),
  });
  await page.goto("/");
  await expect(page.getByText("Current run")).toBeVisible();
  await expect(page.getByText("capped at 2 claims")).toBeVisible();
  const first = page.locator(".todos li").first();
  await expect(first.getByText("In progress")).toBeVisible();
  await request.put(`/api/runs/${String(run.run_id)}/todos`, {
    data: todos("completed"),
  });
  await expect(first.getByText("Done")).toBeVisible();
});

test("a claim shows what the agent read", async ({ page, request }) => {
  await request.post("/api/claims/CLM-1012/start");
  await request.post("/api/claims/CLM-1012/steps", {
    data: { text: "Read claims manual 9: Repeat claims" },
  });
  await page.goto("/#/claims/CLM-1012");
  await expect(page.getByText("What the agent read")).toBeVisible();
  await expect(
    page.getByText("claims manual 9: Repeat claims", { exact: true }),
  ).toBeVisible();
});

test("the instructions page shows both sets of instructions", async ({
  page,
}) => {
  await page.goto("/#/instructions");
  await expect(
    page.getByRole("heading", { name: "Running the queue" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Working a claim" }),
  ).toBeVisible();
  await expect(
    page.getByText(/you hand each claim to a claim agent/),
  ).toBeVisible();
  await expect(page.getByText(/You decide one travel/)).toBeVisible();
});
