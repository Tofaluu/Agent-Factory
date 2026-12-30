import { expect, test, type Page } from '@playwright/test'

// These run on the online demo, so they also prove that it works without a server.
let problems: string[] = []
test.beforeEach(({ page }) => {
  problems = []
  page.on('pageerror', (error) => problems.push(error.message))
  page.on('console', (line) => line.type() === 'error' && problems.push(line.text()))
})
test.afterEach(() => expect(problems).toEqual([]))

const fits = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)

test('Live says who works, on what, and who is stuck', async ({ page }) => {
  await page.goto('./')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('4 agents working')
  const now = page.locator('.right-now > li')
  await expect(now).toHaveCount(4)
  await expect(now.first()).toContainText('fix the seat map, which shows taken seats as free')
  await expect(now.first()).toContainText('May be stuck: test_seat_map.py failed')
  const codex = now.filter({ has: page.getByRole('heading', { name: /^Codex/ }) })
  await expect(codex).toContainText('Search, photos and fares are done.')
  // The rows can be seen without scrolling.
  expect((await page.locator('.floor .lane').first().boundingBox())!.y).toBeLessThan(720)
  await codex.getByRole('button').click()
  await expect(codex).toContainText('You asked“Finish the holiday timetable and the new seat map today.')
  await expect(codex).toContainText("NowSearch, photos and fares are done. I'm putting them together")
  const claude = now.filter({ has: page.getByRole('heading', { name: /^Claude/ }) })
  await expect(claude).toContainText('You answered “yes please”')
  await expect(claude.locator('ol')).toHaveCount(0)
  await claude.getByRole('button').click()
  await expect(claude).toContainText(
    '“yes please”answering “Shall I show the prices on the booking page too?”',
  )
  await expect(claude.locator('ol li').first()).toContainText('Run every check on the new booking prices')
  await expect(page.getByText('Biggest bottleneck this week:')).toBeVisible()
})

test('a row opens with its goal, its step and what it did', async ({ page }) => {
  await page.goto('./')
  const claude = page.locator('.floor').getByRole('button', { name: /^Claude/ })
  await claude.click()
  await expect(claude).toHaveAttribute('aria-expanded', 'true')
  await expect(page.getByText('Season tickets and price rules')).toBeVisible()
  await expect(page.getByText('Step 3 of 4: Prices on the booking page')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Last steps' })).toBeVisible()
})

test('Replay goes back in time and returns to now', async ({ page }) => {
  await page.goto('./')
  await page.getByRole('button', { name: 'Replay' }).click()
  await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible()
  await expect(page.getByText('May be stuck')).toHaveCount(0) // that is about now
  await page.getByRole('button', { name: 'Back to now' }).click()
  await expect(page.getByText('May be stuck')).toBeVisible()
})

test('a page is shown whole, not piece by piece', async ({ page }) => {
  await page.goto('./')
  await expect(page.locator('.right-now')).toBeVisible()
  await page.evaluate(() => {
    const seen: string[] = ((window as unknown as { seen: string[] }).seen = [])
    new MutationObserver(() => {
      const main = document.querySelector('main')!
      if (main.innerText.includes('Loading')) seen.push(location.hash + ' was loading')
      if (
        main.querySelector('h1')?.textContent?.includes('of agent time') &&
        !main.querySelector('.conclusions')
      )
        seen.push('time without its conclusions')
    }).observe(document.querySelector('main')!, { childList: true, subtree: true })
  })
  for (const [name, heading] of [
    ['Bottlenecks', /of agent time/],
    ['Cost', /at API prices/],
    ['Reviews', /passed the first review/],
    ['Compare', /./],
    ['Tickets', /./],
    ['Live', /agents working/],
  ] as const) {
    await page.getByRole('link', { name, exact: true }).click()
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(heading)
  }
  expect(await page.evaluate(() => (window as unknown as { seen: string[] }).seen)).toEqual([])
})

test('earlier hours can be shown', async ({ page }) => {
  await page.goto('./')
  await page.getByRole('button', { name: 'Earlier' }).click()
  await expect(page.getByRole('button', { name: 'Later' })).toBeEnabled()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(
    /Nobody was working|agents? working|Nobody worked/,
  )
})

test('Bottlenecks begins with conclusions, and a ticket opens from there', async ({ page }) => {
  await page.goto('./#/time')
  const first = page.locator('.conclusions li')
  await expect(first).toHaveCount(3)
  await expect(first.filter({ hasText: 'after its first review' })).toContainText(
    'Make it a rule in the ticket',
  )
  await page.locator('.conclusions a[href^="#/t/"]').click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Snack orders')
})

for (const [route, heading] of [
  ['/all', /./],
  ['/time', /of agent time/],
  ['/tokens', /at API prices/],
  ['/find/seat', /Search/],
  ['/reviews', /passed the first review/],
  ['/compare', /./],
  ['/reasons', /./],
] as const)
  test(`${route} opens and fits a phone`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 800 })
    await page.goto('./#' + route)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(heading)
    expect(await fits(page)).toBe(true)
  })

test('dark is the default, and light is remembered', async ({ page }) => {
  const scheme = () => page.evaluate(() => getComputedStyle(document.documentElement).colorScheme)
  await page.goto('/')
  expect(await scheme()).toBe('dark')
  await page.getByRole('button', { name: 'Light mode' }).click()
  expect(await scheme()).toBe('light')
  await page.reload()
  expect(await scheme()).toBe('light')
  await page.getByRole('button', { name: 'Dark mode' }).click()
  await page.reload()
  expect(await scheme()).toBe('dark')
})

test('a command opens to its tickets and agents', async ({ page }) => {
  await page.goto('./#/time')
  const first = page.locator('.stacks a').first()
  const name = await first.textContent()
  await first.click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText(name + ' kept agents waiting for')
  await expect(page.getByRole('heading', { name: 'Tickets and projects' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'By whom' })).toBeVisible()
  expect(await fits(page)).toBe(true)
})

test('cost can be shown in tokens, and a conversation opens from there', async ({ page }) => {
  await page.goto('./#/tokens')
  await page.getByRole('button', { name: 'Tokens' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/new tokens read/)
  await page.getByRole('button', { name: 'Dollars' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/^\$[\d,.]+ at API prices/)
  const biggest = page.locator('.bars a[href^="#/s/"]').first(),
    name = await biggest.textContent()
  await biggest.click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(name!)
  await expect(page.getByText(/^Began/)).toBeVisible()
  expect(await fits(page)).toBe(true)
})

test('the search answers while typing, and "/" opens it', async ({ page }) => {
  await page.goto('./')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await page.keyboard.press('/')
  await page.getByRole('searchbox').fill('seat')
  await expect(page.getByRole('heading', { name: /^Tickets/ })).toBeVisible()
  await page.locator('.found a[href^="#/t/"]').first().click()
  await expect(page.getByRole('heading', { name: 'What happened' })).toBeVisible()
  await page.goBack()
  await expect(page.getByRole('searchbox')).toHaveValue('seat')
  await page.getByRole('searchbox').fill('zzzz')
  await expect(page.getByText('Nothing has these words')).toBeVisible()
})

test('a ticket says what it is for and what it needs', async ({ page }) => {
  await page.goto('./#/all')
  const row = page.getByRole('link', { name: /Printable timetable/ })
  await expect(row).toContainText('hang the timetable on the wall')
  await expect(row).toContainText('Needs from you: one page for all piers')
  await row.click()
  await expect(page.getByRole('heading', { name: 'What it needs from you' })).toBeVisible()
  await expect(page.getByText('One page for all piers, or a page for each pier?')).toBeVisible()
  await expect(page.getByRole('button', { name: /^Copy a message for/ })).toBeVisible()
})

test('the demo says what it is, and its agents go on working', async ({ page }) => {
  await page.clock.install()
  await page.goto('./')
  await expect(page.getByRole('link', { name: 'Get it on GitHub' })).toBeVisible()
  const now = page.locator('.right-now > li')
  await expect(page.getByText('May be stuck')).toBeVisible()
  await page.clock.runFor(24_000)
  await expect(page.getByText('May be stuck')).toHaveCount(0)
  await expect(now.filter({ hasText: 'Fixed: taken seats show as taken.' })).toHaveCount(1)
  await page.clock.runFor(22_000)
  await expect(now.filter({ hasText: 'Waiting for you' })).toContainText('Claude')
  await expect(now.filter({ hasText: 'Just started' })).toContainText('Reviewer')
  await page.clock.runFor(30_000)
  await expect(page.getByText('May be stuck')).toBeVisible() // from the start again
})
