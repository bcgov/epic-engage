import { ITenantDetail } from 'constants/types';

declare global {
    interface Window {
        _env_: {
            VITE_API_URL: string;
            VITE_PUBLIC_URL: string;
            VITE_REDASH_PUBLIC_URL: string;
            VITE_REDASH_COMMENTS_PUBLIC_URL: string;

            // Analytics
            VITE_ANALYTICS_API_URL: string;

            // Penguin Analytics (event tracking)
            VITE_PENGUIN_URL: string;
            VITE_PENGUIN_ENABLED: string;

            // Keycloak
            VITE_KEYCLOAK_URL: string;
            VITE_KEYCLOAK_CLIENT: string;
            VITE_KEYCLOAK_REALM: string;
            VITE_KEYCLOAK_ADMIN_ROLE: string;

            // Constants
            VITE_ENGAGEMENT_PROJECT_TYPES: string;
            VITE_SITE_UPDATE_BANNER_ENABLED: string;

            //tenant
            VITE_IS_SINGLE_TENANT_ENVIRONMENT: string;
            VITE_DEFAULT_TENANT: string;

            [key: string]: string;
        };
    }
}

export const getEnv = (key: string, defaultValue = ''): string => {
    if (typeof window !== 'undefined' && window._env_ && window._env_[key] !== undefined) {
        return window._env_[key];
    }
    // For Jest and Node environments, use process.env
    // Read through globalThis: in dev, vite-plugin-node-polyfills rewrites a bare `process` to its shim,
    // whose env is empty, while Vite's client publishes the `define` values on the real global.
    const processEnv = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env;
    if (processEnv?.[key]) {
        return processEnv[key] as string;
    }
    return defaultValue;
};

// adding localStorage to access the MET API from external sources(eg: web-components)
const API_URL = localStorage.getItem('met-api-url') || getEnv('VITE_API_URL');
const PUBLIC_URL = localStorage.getItem('met-public-url') || getEnv('VITE_PUBLIC_URL');
const REDASH_DASHBOARD_URL = getEnv('VITE_REDASH_PUBLIC_URL');
const REDASH_CMNTS_DASHBOARD_URL = getEnv('VITE_REDASH_COMMENTS_PUBLIC_URL');
const CENTRE_API_URL = getEnv('VITE_CENTRE_API_URL');
// EPIC.centre's site, where staff without access are sent to request it
const CENTRE_URL = getEnv('VITE_CENTRE_URL');

// adding localStorage to access the MET Analytics API from external sources(eg: web-components)
const ANALYTICS_API_URL = localStorage.getItem('analytics-api-url') || getEnv('VITE_ANALYTICS_API_URL');

// Penguin Analytics (event tracking)
const PENGUIN_ANALYTICS_URL = getEnv('VITE_PENGUIN_URL', '/analytics');
const PENGUIN_ENABLED = getEnv('VITE_PENGUIN_ENABLED', 'false') === 'true';

// Keycloak Environment Variables
const KC_URL = getEnv('VITE_KEYCLOAK_URL');
const KC_CLIENT = getEnv('VITE_KEYCLOAK_CLIENT');
const KC_REALM = getEnv('VITE_KEYCLOAK_REALM');
const KC_ADMIN_ROLE = getEnv('VITE_KEYCLOAK_ADMIN_ROLE');

// App constants
const ENGAGEMENT_PROJECT_TYPES: string[] = getEnv(
    'VITE_ENGAGEMENT_PROJECT_TYPES',
    'Energy-Electricity,Energy - Petroleum & Natural Gas,' +
        'Food Processing,' +
        'Industrial,' +
        'Mines,' +
        'Other,' +
        'Tourist Destination Resorts,' +
        'Transportation,' +
        'Waste Disposal,' +
        'Water Management',
).split(',');

const SITE_UPDATE_BANNER_ENABLED = getEnv('VITE_SITE_UPDATE_BANNER_ENABLED', 'false') === 'true';

// tenant config
const IS_SINGLE_TENANT_ENVIRONMENT = getEnv('VITE_IS_SINGLE_TENANT_ENVIRONMENT', 'true') === 'true';
const DEFAULT_TENANT = getEnv('VITE_DEFAULT_TENANT');

export const AppConfig = {
    apiUrl: API_URL,
    analyticsApiUrl: ANALYTICS_API_URL,
    publicUrl: PUBLIC_URL,
    redashDashboardUrl: REDASH_DASHBOARD_URL,
    redashCmntsDashboardUrl: REDASH_CMNTS_DASHBOARD_URL,
    centreApiUrl: CENTRE_API_URL,
    centreUrl: CENTRE_URL,
    penguinUrl: PENGUIN_ANALYTICS_URL,
    penguinEnabled: PENGUIN_ENABLED,
    keycloak: {
        url: KC_URL || '',
        clientId: KC_CLIENT || '',
        realm: KC_REALM || '',
        adminRole: KC_ADMIN_ROLE || 'admin',
    },
    constants: {
        engagementProjectTypes: ENGAGEMENT_PROJECT_TYPES,
    },
    featureFlags: {
        siteUpdateBanner: SITE_UPDATE_BANNER_ENABLED,
    },
    tenant: {
        isSingleTenantEnvironment: IS_SINGLE_TENANT_ENVIRONMENT,
        defaultTenant: DEFAULT_TENANT,
    },
};

export const getTenantDetail = (): ITenantDetail => ({
    realm: getEnv('VITE_KEYCLOAK_REALM'),
    url: getEnv('VITE_KEYCLOAK_URL'),
    clientId: getEnv('VITE_KEYCLOAK_CLIENT'),
});
