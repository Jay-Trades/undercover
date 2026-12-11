import { expect, test, type APIRequestContext } from "@playwright/test";

// Each test works its own claim, so the tests can run in parallel on one database.

async function start(request: APIRequestContext, claimId: string) {
  const response = await request.post(`/api/claims/${claimId}/start`);
  expect(response.ok()).toBe(true);
}

async function addStep(
  request: APIRequestContext,
  claimId: string,
  text: string,
) {
  const response = await request.post(`/api/claims/${claimId}/steps`, {
    data: { text },
  });
  expect(response.ok()).toBe(true);
}

test("the queue shows every claim and updates without a reload", async ({
  page,
  request,
}) => {
  await start(request, "CLM-1002");
  await page.goto("/");
  await expect(page.locator("tbody tr")).toHaveCount(25);
  const row = page.getByTestId("CLM-1003");
  await expect(row.getByText("Waiting", { exact: true })).toBeVisible();
  await start(request, "CLM-1003");
  await expect(row.getByText("In progress")).toBeVisible();
});

test("a claim shows its story", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page.getByText("My flight home from Rome")).toBeVisible();
  await expect(
    page.getByText("Meridian Air cancellation notice"),
  ).toBeVisible();
});

test("the instructions page shows the agent's instructions", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(page.getByText("You are the UnderCover Agent.")).toBeVisible();
});

test("new steps appear while the agent works", async ({ page, request }) => {
  await start(request, "CLM-1004");
  await addStep(request, "CLM-1004", "Called get_claim(claim_id=CLM-1004)");
  await page.goto("/#/claims/CLM-1004");
  await expect(
    page.getByText("Called get_claim(claim_id=CLM-1004)"),
  ).toBeVisible();
  await addStep(request, "CLM-1004", "Called get_policy(policy_id=POL-2004)");
  await expect(
    page.getByText("Called get_policy(policy_id=POL-2004)"),
  ).toBeVisible();
});

test("a handler signs off a payout over $1,000", async ({ page, request }) => {
  await start(request, "CLM-1005");
  const decision = await request.post("/api/claims/CLM-1005/decision", {
    data: {
      decision: "approve",
      payout: 1200,
      reason: "Covered by the wording.",
      policy_section: "Section 6, Passport and Travel Documents",
    },
  });
  expect(decision.ok()).toBe(true);
  await page.goto("/#/claims/CLM-1005");
  await expect(
    page.locator(".claim-header").getByText("Waiting for sign-off"),
  ).toBeVisible();
  await expect(page.getByText("Not paid")).toBeVisible();
  await page.getByLabel("Handler").selectOption({ label: "Dana Whitfield" });
  await page.getByRole("button", { name: "Sign off payment" }).click();
  await expect(
    page.locator(".claim-header").getByText("Decided"),
  ).toBeVisible();
  await expect(page.getByText(/^Paid \$1,200\.00 on/)).toBeVisible();
});
