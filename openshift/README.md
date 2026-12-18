# Openshift Configuration

Commands and notes to deploy MET to a Openshift environment.

## Quick Links

- [Deployment Guide](#deployment-configuration)
- [Database Setup](#database-configuration)
- **[Penguin Analytics Integration](../docs/Penguin_Analytics_Integration.md)** - Event tracking setup

## Build Configuration

Github actions are being used for building images but **IF NECESSARY** to use openshift, 
follow the steps below:

In the tools namespace use the following to create the build configurations:

```
    oc process -f ./web.bc.yml | oc create -f -
```

```
    oc process -f ./api.bc.yml | oc create -f -
```

```
    oc process -f ./notify-api.bc.yml | oc create -f -
```

```
    oc process -f ./cron.bc.yml | oc create -f -
```

```
    oc process -f ./met-analytics.bc.yml | oc create -f -
```

```
    oc process -f ./analytics-api.bc.yml | oc create -f -
```

## Image Puller Configuration

Allow image pullers from the other namespaces to pull images from tools namespace:

```yaml
kind: RoleBinding
apiVersion: rbac.authorization.k8s.io/v1
metadata:
  name: 'system:image-puller'
  namespace: e903c2-tools
subjects:
  - kind: ServiceAccount
    name: default
    namespace: e903c2-dev
  - kind: ServiceAccount
    name: default
    namespace: e903c2-test
  - kind: ServiceAccount
    name: default
    namespace: e903c2-prod
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: ClusterRole
  name: 'system:image-puller'
```

## Database Configuration

Inntall an instance of patroni using helm chart:

```
helm repo add patroni-chart https://bcgov.github.io/nr-patroni-chart
helm install -n <namespace> met-patroni patroni-chart/patroni
```

If HA is not necessary create a instance of a postgresql database:

```
oc new-app --template=postgresql-persistent -p POSTGRESQL_DATABASE=app -p DATABASE_SERVICE_NAME=met-postgresql
```

### Setup

1. Users Setup script is located at /tools/postgres/init/00_postgresql-user-setup.sql
1. Initial database setup script is located at /tools/postgres/init/01_postgresql-schema-setup.sql
1. Openshift secret yaml is located at ./database-users.secret.yml

## Restore Backup Script

Backups are generated daily by the dc "backup" in the test and production realms and are composed by a SQL script containing the database structure + data.

To restore the backup follow these steps:

1. Connect to openshift using the terminal/bash and set the project (test/prod).
1. Transfer the backup file to your local using the command below:

    ```bash
    oc rsync <backup-pod-name>:/backups/daily/<date> <local-folder>
    ```

    This copies the folder and contents from the pod to the local folder.

1. Extract backup script using gzip:

    ```bash
    gzip -d <file-name>
    ```

1. Connect to the patroni database pod using port-forward:

    ```bash
    oc port-forward met-patroni-<master_pod> 5432:5432
    ```

1. Manually create the database (drop if necessary):

    ```bash
    psql -h localhost -p 5432 -U postgres -c 'create database app;'
    ```

1. Manually update with passwords and run the users setup script (if new server):

    ```bash
    psql -h localhost -U postgres -p 5432 -a -q -f ./postgresql-user-setup.sql
    ```

1. Execute the script to restore the database:

    ```bash
    psql -h localhost -d app -U postgres -p 5432 -a -q -f <path-to-file>
    ```
    
    **Note:** Should the restore fail due to roles not being found, the following psql commands can be ran from within the database pod to alter the roles
    ``` 
      alter role met WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION
	      PASSWORD 'met';

      alter role analytics WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION
	      PASSWORD 'analytics';

      alter role redash WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION
	      PASSWORD 'redash';
      
      alter role dagster WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION
	      PASSWORD 'dagster';

    ```
    Once the roles are altered the restore script can be ran again.

## Deployment Configuration

In each environment namespace (dev, test, prod) use the following
IMAGE_TAG values of the following commands should also be changed to reflect the environment they will be installed to

Deploy the web application:
```
oc process -f ./web.dc.yml \
  -p ENV=<dev/test/prod> \
  -p IMAGE_TAG=<dev/test/prod> \
  | oc create -f -
```

Deploy the api application:
```
oc process -f ./api.dc.yml \
  -p ENV=<dev/test/prod> \
  -p IMAGE_TAG=<dev/test/prod> \
  -p KC_DOMAIN=test.loginproxy.gov.bc.ca \
  -p S3_BUCKET=met-test \
  -p SITE_URL=https://met-web-test.apps.gold.devops.gov.bc.ca \
  -p MET_ADMIN_CLIENT_SECRET=<SERVICE_ACCOUNT_SECRET> \
  -p NOTIFICATIONS_EMAIL_ENDPOINT=https://met-notify-api-test.apps.gold.devops.gov.bc.ca/api/v1/notifications/email \
  | oc create -f -

```

Deploy the notify api application:
```
oc process -f ./notify-api.dc.yml \
  -p ENV=<dev/test/prod> \
  -p IMAGE_TAG=<dev/test/prod> \
  -p KC_DOMAIN=test.loginproxy.gov.bc.ca \
  -p GC_NOTIFY_API_KEY=<GC_NOTIFY_API_KEY> \
  | oc create -f -

```

Deploy the cron job application:
```
oc process -f ./cron.dc.yml \
  -p ENV=<dev/test/prod> \
  -p IMAGE_TAG=<dev/test/prod> \
  -p KC_DOMAIN=test.loginproxy.gov.bc.ca \
  -p SITE_URL=https://met-web-test.apps.gold.devops.gov.bc.ca \
  -p MET_ADMIN_CLIENT_SECRET=<SERVICE_ACCOUNT_SECRET> \
  -p NOTIFICATIONS_EMAIL_ENDPOINT=https://met-notify-api-test.apps.gold.devops.gov.bc.ca/api/v1/notifications/email \
  | oc create -f -

```

Deploy the analytics api 
```
oc process -f ./analytics-api.dc.yml \
 -p ENV=<dev/test/prod> \
 -p IMAGE_TAG=<dev/test/prod>
 | oc create -f -
```

Deploy the redash analytics helm chart:
```
cd redash
helm dependency build
helm install met-analytics ./ -f ./values.yaml --set redash.image.tag=test
```

### Email key Secret

The met-api and met-cron pods read `EMAIL_SECRET_KEY` from the Secret `met-email-key`. The pods do not start without it. `oc create` fails if the Secret already exists.

In a namespace that already runs met-api, the Secret must hold the value the namespace already uses. Create it before the next `helm upgrade`, because the upgrade removes the key from the `met-api` ConfigMap. This command copies the value without printing it:

```bash
V=$(oc get cm met-api -n <namespace> -o jsonpath='{.data.EMAIL_SECRET_KEY}')
if [ -n "$V" ]; then printf '%s' "$V" | oc create secret generic met-email-key -n <namespace> --from-file=EMAIL_SECRET_KEY=/dev/stdin; else echo 'Value empty or unreadable. Secret not created.'; fi; unset V
```

If the command prints "Secret not created", do not run `helm upgrade`. Agree the value with the team first, then create the Secret with the command below.

Any value that differs from the one the namespace uses, even if that one is empty, is a key change. Stored participant email addresses are signed with the key and stop decoding after a change. You re-sign the stored addresses under the key in the Secret, with the met-api and met-cron pods stopped, before the pods start with it.

In a new namespace, type the value at the prompt. It does not show on screen or in shell history:

```bash
IFS= read -rsp 'EMAIL_SECRET_KEY: ' KEY; echo
if [ -n "$KEY" ]; then printf '%s' "$KEY" | oc create secret generic met-email-key -n <namespace> --from-file=EMAIL_SECRET_KEY=/dev/stdin; else echo 'Value empty. Secret not created.'; fi; unset KEY
```

### Send mail through eagle-notify

This section moves prod ENGAGE mail (met-api and met-cron) from the GC Notify relay `notify-api` to Eagle Notify and back. The switch is one ConfigMap key in each app.

When `EAGLE_NOTIFY_EMAIL_ENDPOINT` is non-empty, the app posts there with the EPIC service account (`EPIC_*` keys of Secret `epic-keycloak-details`). When it is empty, the app posts to `NOTIFICATIONS_EMAIL_ENDPOINT` (the `notify-api` relay) with the MET service account token.

Rollback sets the key to empty and restarts. It works only while all of these hold:

- `NOTIFICATIONS_EMAIL_ENDPOINT` is set in both ConfigMaps.
- `notify-api` is up.
- GC Notify still accepts its key.
- `MET_ADMIN_CLIENT_ID`, `MET_ADMIN_CLIENT_SECRET` and `JWT_OIDC_ISSUER` reach the met-cron container. The met-cron chart sets none of them, so after rollback every met-cron mail job fails with `Missing required parameters` before reaching `notify-api`.

A met-cron job fails only when it has mail to send. A close-out mail that fails is not sent again, because the engagement is already closed.

If a check in step 3 fails, rollback is not available for met-cron. Decide before step 4.

Both charts have a `values.prod.yaml` that sets the Eagle Notify endpoint. After a rollback, do not run `helm upgrade` with it until you redo the switch, or mail moves back to Eagle Notify.

The upgrade also removes `EMAIL_SECRET_KEY` from the `met-api` ConfigMap, and the pods read it from `met-email-key`, so they fail without that Secret. No deploy workflow or `openshift/deploy.sh` runs helm.

The `met-api` values file leaves `ACCESS_REQUEST_EMAIL_ADDRESS` empty. A prod `met-api` upgrade must pass the live address with `--set configMapData.ACCESS_REQUEST_EMAIL_ADDRESS=<live value>`, read from ConfigMap `met-api`, or the access-request mail stops.

No read below prints a secret value.

1. Check access. Expect Deployments.

    ```bash
    oc login --web https://api.gold.devops.gov.bc.ca:6443
    oc whoami
    oc get deploy,dc -n c72cba-prod | grep -E 'met-(api|cron)|notify-api'
    helm list -n c72cba-prod
    ```

1. Read the config. The two `jsonpath` ConfigMap reads print non-secret URLs.

    ```bash
    oc get cm met-api -n c72cba-prod -o go-template='{{range $k, $v := .data}}{{$k}}{{"\n"}}{{end}}'
    oc get cm met-cron -n c72cba-prod -o go-template='{{range $k, $v := .data}}{{$k}}{{"\n"}}{{end}}'
    oc get cm met-api -n c72cba-prod -o jsonpath='{.data.NOTIFICATIONS_EMAIL_ENDPOINT}{"\n"}'
    oc get cm met-cron -n c72cba-prod -o jsonpath='{.data.NOTIFICATIONS_EMAIL_ENDPOINT}{"\n"}'
    oc get secret epic-keycloak-details -n c72cba-prod -o go-template='{{range $k, $v := .data}}{{$k}}{{"\n"}}{{end}}'
    oc get deploy met-api -n c72cba-prod -o jsonpath='{.spec.template.spec.containers[?(@.name=="met-api")].envFrom[*].secretRef.name}{"\n"}'
    oc get deploy met-cron -n c72cba-prod -o jsonpath='{.spec.template.spec.containers[?(@.name=="met-cron")].env[*].name}{"\n"}'
    oc get deploy met-cron -n c72cba-prod -o jsonpath='{.spec.template.spec.containers[?(@.name=="met-cron")].envFrom[*].configMapRef.name}{"\n"}'
    oc get secret met-email-key -n c72cba-prod
    ```

    The Secret must list `EPIC_KEYCLOAK_SERVICE_ACCOUNT_ID`, `EPIC_KEYCLOAK_SERVICE_ACCOUNT_SECRET`, `EPIC_KC_CLIENT_ID` and `EPIC_JWT_OIDC_ISSUER`.

    met-api passes when its `envFrom` lists `epic-keycloak-details`; its env names never list the `EPIC_*` keys. met-cron passes when its env names list the same four keys and its `envFrom` lists `met-cron`. The met-cron env entries are `optional`, so the Secret key list is the real check.

    Check that the service account in `epic-keycloak-details` matches its sender entry in Eagle Notify, as the Subscriptions and mail page in the Notify section of the EPIC developer docs site describes.

1. Check rollback.

    ```bash
    oc logs deploy/notify-api -n c72cba-prod --since=72h | grep -ci error
    oc exec deploy/met-cron -c met-cron -n c72cba-prod -- sh -c 'env | cut -d= -f1 | grep -E "^(MET_ADMIN_CLIENT_ID|MET_ADMIN_CLIENT_SECRET|JWT_OIDC_ISSUER)$"'
    oc get pods -n c72cba-prod | grep met-patroni16
    oc exec met-patroni16-0 -n c72cba-prod -- psql -U postgres -At -d app -c "select job_name, started_at, success, error_type from analytics.job_run_log where job_name = 'PUBLISH_EMAIL' and started_at > (now() at time zone 'utc') - interval '72 hours' order by started_at desc limit 10"
    ```

    Expect a low error count, three names from `env`, and `PUBLISH_EMAIL` rows with `success` `t`. A missing name means met-cron cannot roll back. A `PUBLISH_EMAIL` row with `success` `t` also appears when there was nothing to send.

    Confirm the database pod, container and database name on the day: this repo does not define them.

1. Switch both apps in one go.

    ```bash
    oc patch cm met-api -n c72cba-prod --type merge -p '{"data":{"EAGLE_NOTIFY_EMAIL_ENDPOINT":"https://epic-notify-api-fc-prod.azurewebsites.net/api/messages","CLOSED_ENGAGEMENT_REJECTED_EMAIL_TEMPLATE_ID":"e942dea1-094e-4021-9aac-21a0ac1f240d"}}'
    oc patch cm met-cron -n c72cba-prod --type merge -p '{"data":{"EAGLE_NOTIFY_EMAIL_ENDPOINT":"https://epic-notify-api-fc-prod.azurewebsites.net/api/messages"}}'
    oc rollout restart deployment/met-api deployment/met-cron -n c72cba-prod
    oc rollout status deployment/met-api -n c72cba-prod
    oc rollout status deployment/met-cron -n c72cba-prod
    oc exec deploy/met-cron -c met-cron -n c72cba-prod -- printenv EAGLE_NOTIFY_EMAIL_ENDPOINT
    ```

    Only met-api reads the template id.

1. Send one mail from met-api to yourself with the access-request template. Replace `<your address>` in both places. No exception means Eagle Notify accepted it (an invalid address returns quietly), and the prod Notify staff site shows Delivered.

    ```bash
    oc exec deploy/met-api -c met-api -n c72cba-prod -- python -c "
    from met_api import create_app
    from met_api.config import get_gc_notify_config
    from met_api.utils.notification import send_email
    app = create_app()
    with app.app_context():
        args = {'first_name': 'Test', 'last_name': 'Mail', 'username': 'test', 'email_address': '<your address>', 'grant_access_url': 'https://example.invalid', 'email_environment': 'Switch-over test'}
        send_email('Eagle Notify switch-over test', '<your address>', '<p>Switch-over test.</p>', args, get_gc_notify_config('ACCESS_REQUEST_EMAIL_TEMPLATE_ID'))
        print('sent')
    "
    ```

1. Watch the first met-cron runs: `PUBLISH_EMAIL` every 5 minutes, `CLOSING_SOON_EMAIL` at 16:00 daily and `ENGAGEMENT_CLOSEOUT` at 17:00 daily (UTC in `met-cron/cron/crontab`; confirm the pod time zone). The query shows the last run of each mail job; clean is `success` `t`, but a run with nothing to send also shows `t`. To see whether mail was sent, read the `emails:` lines in the met-cron log, which count the mails sent and failed.

    ```bash
    oc exec met-patroni16-0 -n c72cba-prod -- psql -U postgres -At -d app -c "select distinct on (job_name) job_name, started_at, success, error_type from analytics.job_run_log where job_name in ('PUBLISH_EMAIL', 'CLOSING_SOON_EMAIL', 'ENGAGEMENT_CLOSEOUT') order by job_name, started_at desc"
    ```

1. Roll back: empty the key on both ConfigMaps and restart.

    ```bash
    oc patch cm met-api -n c72cba-prod --type merge -p '{"data":{"EAGLE_NOTIFY_EMAIL_ENDPOINT":""}}'
    oc patch cm met-cron -n c72cba-prod --type merge -p '{"data":{"EAGLE_NOTIFY_EMAIL_ENDPOINT":""}}'
    oc rollout restart deployment/met-api deployment/met-cron -n c72cba-prod
    oc rollout status deployment/met-api -n c72cba-prod
    oc rollout status deployment/met-cron -n c72cba-prod
    ```

    Repeat the mail from step 5 to test met-api. Run the step 6 query after the next `PUBLISH_EMAIL` run to test met-cron. A token error there means the MET keys are missing from met-cron.

1. After a clean run, update the prod ENGAGE sentences in the ENGAGE section of the Subscriptions and mail page, in the Notify section of the EPIC developer docs site. Keep `notify-api` until the soak ends.

### Additional NetworkPolicies

Allows the connections between pods whithin the realm (API pods can connect to the database pods):

```yaml
spec:
  podSelector: {}
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              environment: test
              name: e903c2
  policyTypes:
    - Ingress
```

Allow public accecss to the created routes by creating the network policy:

```yaml
kind: NetworkPolicy
apiVersion: networking.k8s.io/v1
metadata:
  name: allow-from-openshift-ingress
  namespace: e903c2-<ENV>
spec:
  podSelector: {}
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              network.openshift.io/policy-group: ingress
  policyTypes:
    - Ingress
```
