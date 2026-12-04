pipeline {
    agent any

    options {
        buildDiscarder(logRotator(numToKeepStr: '15'))
        timestamps()
        timeout(time: 20, unit: 'MINUTES')
        disableConcurrentBuilds()
    }

    triggers {
        // Trigger automatically when GitHub pushes a commit via Webhook
        githubPush()
    }

    environment {
        APP_NAME        = 'shoppulse'
        REGISTRY        = 'docker.io'
        // Replace 'your-dockerhub-user' or configure via Jenkins Credential ID 'dockerhub-creds'
        IMAGE_REPO      = 'your-dockerhub-user/shoppulse'
        GIT_SHA         = sh(script: 'git rev-parse --short HEAD || echo dev', returnStdout: true).trim()
        IMAGE_TAG       = "${env.BUILD_NUMBER}-${env.GIT_SHA}"
        FULL_IMAGE      = "${env.REGISTRY}/${env.IMAGE_REPO}:${env.IMAGE_TAG}"
        LATEST_IMAGE    = "${env.REGISTRY}/${env.IMAGE_REPO}:latest"
        K8S_NAMESPACE   = 'shoppulse'
        K8S_DEPLOYMENT  = 'shoppulse-api'
        DEPLOY_URL      = 'http://localhost:30080'
    }

    stages {
        stage('1. Checkout SCM') {
            steps {
                checkout scm
                sh 'git log -1 --oneline || true'
            }
        }

        stage('2. Unit & Integration Tests') {
            steps {
                sh 'python3 scripts/run_tests_junit.py test-results.xml'
            }
            post {
                always {
                    junit allowEmptyResults: false, testResults: 'test-results.xml'
                }
            }
        }

        stage('3. Code Quality & Bytecode Check') {
            steps {
                sh '''
                    python3 -m compileall -q app tests scripts
                    echo "Syntax and bytecode verification passed."
                '''
            }
        }

        stage('4. Build Docker Image') {
            steps {
                sh """
                    docker build \
                        --build-arg APP_VERSION=${env.IMAGE_TAG} \
                        -t ${env.FULL_IMAGE} \
                        -t ${env.LATEST_IMAGE} .
                """
            }
        }

        stage('5. Trivy Container Security Scan') {
            steps {
                sh """
                    if command -v trivy >/dev/null 2>&1; then
                        trivy image --exit-code 1 --severity CRITICAL,HIGH --no-progress ${env.FULL_IMAGE}
                    else
                        echo "[WARN] Trivy not installed on Jenkins agent; running Docker-based Trivy scan..."
                        docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
                            aquasec/trivy:0.56.2 image --exit-code 1 --severity CRITICAL,HIGH --no-progress ${env.FULL_IMAGE}
                    fi
                """
            }
        }

        stage('6. Push Image to Registry') {
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'dockerhub-creds',
                    usernameVariable: 'DOCKER_USER',
                    passwordVariable: 'DOCKER_PASS'
                )]) {
                    sh '''
                        echo "$DOCKER_PASS" | docker login -u "$DOCKER_USER" --password-stdin
                        docker push ${FULL_IMAGE}
                        docker push ${LATEST_IMAGE}
                    '''
                }
            }
        }

        stage('7. Deploy & Rollout to Kubernetes') {
            steps {
                withCredentials([file(credentialsId: 'kubeconfig-file', variable: 'KUBECONFIG')]) {
                    sh """
                        kubectl apply -f k8s/namespace.yaml
                        kubectl apply -f k8s/configmap.yaml
                        kubectl apply -f k8s/secret.yaml
                        kubectl apply -f k8s/deployment.yaml
                        kubectl apply -f k8s/service.yaml
                        kubectl apply -f k8s/hpa.yaml
                        kubectl apply -f k8s/pdb.yaml

                        kubectl -n ${env.K8S_NAMESPACE} set image deployment/${env.K8S_DEPLOYMENT} \
                            shoppulse=${env.FULL_IMAGE} --record

                        if ! kubectl -n ${env.K8S_NAMESPACE} rollout status deployment/${env.K8S_DEPLOYMENT} --timeout=120s; then
                            echo "[ERROR] Rollout failed! Triggering automatic rollback..."
                            kubectl -n ${env.K8S_NAMESPACE} rollout undo deployment/${env.K8S_DEPLOYMENT}
                            exit 1
                        fi

                        kubectl -n ${env.K8S_NAMESPACE} get pods,hpa -o wide
                    """
                }
            }
        }

        stage('8. Post-Deploy Smoke Test') {
            steps {
                sh "python3 scripts/smoke_test.py ${env.DEPLOY_URL}"
            }
        }
    }

    post {
        success {
            echo "Pipeline SUCCEEDED! Deployed ${env.FULL_IMAGE} to Kubernetes namespace '${env.K8S_NAMESPACE}'."
        }
        failure {
            echo "Pipeline FAILED at build #${env.BUILD_NUMBER}. Check logs and JUnit test results."
        }
        always {
            sh 'docker logout || true'
            cleanWs(cleanWhenNotBuilt: false, deleteDirs: true, disableDeferredWipeout: true, notFailBuild: true)
        }
    }
}
