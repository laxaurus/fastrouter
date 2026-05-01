/**
 * E2E tests for LLM Router Portal
 * Using Playwright
 */

const { test, expect } = require('@playwright/test');

const BASE_URL = process.env.TEST_BASE_URL || 'http://localhost:3000';
const API_URL = process.env.TEST_API_URL || 'http://localhost:8000';

test.describe('LLM Router Portal', () => {
  
  test.beforeEach(async ({ page }) => {
    // Navigate to base URL before each test
    await page.goto(BASE_URL);
  });

  test.describe('Authentication', () => {
    
    test('should display login page', async ({ page }) => {
      await expect(page.locator('h2')).toContainText('LLM Router');
      await expect(page.locator('text=Sign in to your account')).toBeVisible();
      await expect(page.locator('input[type="email"]')).toBeVisible();
      await expect(page.locator('input[type="password"]')).toBeVisible();
    });

    test('should navigate to register page', async ({ page }) => {
      await page.click('text=Sign up');
      await expect(page.locator('text=Create your account')).toBeVisible();
    });

    test('should show error for invalid credentials', async ({ page }) => {
      await page.fill('input[type="email"]', 'invalid@example.com');
      await page.fill('input[type="password"]', 'wrongpassword');
      await page.click('button:has-text("Sign in")');
      
      // Wait for error toast
      await expect(page.locator('text=Invalid credentials')).toBeVisible();
    });

    test('should register and login new user', async ({ page }) => {
      const timestamp = Date.now();
      const email = `test${timestamp}@example.com`;
      
      // Navigate to register
      await page.click('text=Sign up');
      
      // Fill registration form
      await page.fill('input[type="text"]', 'Test User');
      await page.fill('input[type="email"]', email);
      await page.fill('input[type="password"]', 'testpassword123');
      await page.click('button:has-text("Create account")');
      
      // Should redirect to dashboard
      await expect(page.locator('text=Dashboard')).toBeVisible();
    });
  });

  test.describe('Dashboard', () => {
    
    test.beforeEach(async ({ page }) => {
      // Login before testing dashboard
      await page.fill('input[type="email"]', 'test@example.com');
      await page.fill('input[type="password"]', 'testpassword123');
      await page.click('button:has-text("Sign in")');
      
      // Wait for dashboard to load
      await expect(page.locator('text=Dashboard')).toBeVisible();
    });

    test('should display dashboard stats', async ({ page }) => {
      await expect(page.locator('text=Total API Keys')).toBeVisible();
      await expect(page.locator('text=Active Keys')).toBeVisible();
      await expect(page.locator('text=Requests (30 days)')).toBeVisible();
      await expect(page.locator('text=Est. Cost (30 days)')).toBeVisible();
    });

    test('should navigate to API keys page', async ({ page }) => {
      await page.click('text=API Keys');
      await expect(page.locator('h1:has-text("API Keys")')).toBeVisible();
    });

    test('should navigate to Usage page', async ({ page }) => {
      await page.click('text=Usage');
      await expect(page.locator('h1:has-text("Usage")')).toBeVisible();
    });

    test('should navigate to Models page', async ({ page }) => {
      await page.click('text=Models');
      await expect(page.locator('h1:has-text("Available Models")')).toBeVisible();
    });

    test('should logout successfully', async ({ page }) => {
      await page.click('text=Sign out');
      await expect(page.locator('text=Sign in to your account')).toBeVisible();
    });
  });

  test.describe('API Keys Management', () => {
    
    test.beforeEach(async ({ page }) => {
      // Login
      await page.fill('input[type="email"]', 'test@example.com');
      await page.fill('input[type="password"]', 'testpassword123');
      await page.click('button:has-text("Sign in")');
      
      // Navigate to API Keys
      await page.click('text=API Keys');
      await expect(page.locator('h1:has-text("API Keys")')).toBeVisible();
    });

    test('should create new API key', async ({ page }) => {
      // Click create button
      await page.click('text=Create New Key');
      
      // Fill form
      await page.fill('input[placeholder*="Production API"]', 'E2E Test Key');
      await page.click('button:has-text("Create")');
      
      // Should show key creation modal
      await expect(page.locator('text=API Key Created')).toBeVisible();
      await expect(page.locator('text=Copy this key now!')).toBeVisible();
    });

    test('should display API key list', async ({ page }) => {
      // Wait for keys to load
      await page.waitForTimeout(1000);
      
      // Check if table or list is visible
      const keysList = page.locator('[class*="Card"]').first();
      await expect(keysList).toBeVisible();
    });
  });

  test.describe('Models Page', () => {
    
    test.beforeEach(async ({ page }) => {
      // Login
      await page.fill('input[type="email"]', 'test@example.com');
      await page.fill('input[type="password"]', 'testpassword123');
      await page.click('button:has-text("Sign in")');
      
      // Navigate to Models
      await page.click('text=Models');
      await expect(page.locator('h1:has-text("Available Models")')).toBeVisible();
    });

    test('should display model cards', async ({ page }) => {
      // Check for model cards
      await expect(page.locator('text=Llama 3.2')).toBeVisible();
      await expect(page.locator('text=GPT-4o')).toBeVisible();
    });

    test('should show pricing information', async ({ page }) => {
      // Check for pricing labels
      await expect(page.locator('text=Input Price')).toBeVisible();
      await expect(page.locator('text=Output Price')).toBeVisible();
    });
  });

  test.describe('Usage Page', () => {
    
    test.beforeEach(async ({ page }) => {
      // Login
      await page.fill('input[type="email"]', 'test@example.com');
      await page.fill('input[type="password"]', 'testpassword123');
      await page.click('button:has-text("Sign in")');
      
      // Navigate to Usage
      await page.click('text=Usage');
      await expect(page.locator('h1:has-text("Usage")')).toBeVisible();
    });

    test('should display usage stats', async ({ page }) => {
      await expect(page.locator('text=Total Requests')).toBeVisible();
      await expect(page.locator('text=Total Tokens')).toBeVisible();
      await expect(page.locator('text=Estimated Cost')).toBeVisible();
    });

    test('should change time period', async ({ page }) => {
      // Change dropdown
      await page.selectOption('select', '7');
      await page.waitForTimeout(500);
      
      // Stats should update
      await expect(page.locator('text=Total Requests')).toBeVisible();
    });
  });

  test.describe('Responsive Design', () => {
    
    test('should be responsive on mobile', async ({ page }) => {
      // Set mobile viewport
      await page.setViewportSize({ width: 375, height: 667 });
      
      // Page should still be functional
      await expect(page.locator('h2')).toContainText('LLM Router');
    });
  });
});
